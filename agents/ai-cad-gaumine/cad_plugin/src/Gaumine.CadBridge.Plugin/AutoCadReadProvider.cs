using System.Diagnostics;
using System.Runtime.CompilerServices;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Gaumine.CadBridge.Core;

namespace Gaumine.CadBridge.Plugin;

/// <summary>
/// Read-only L0 AutoCAD .NET provider.
/// Always marshals calls onto AutoCAD's main UI thread via SynchronizationContext,
/// tracks unique document_id per open Document instance via ConditionalWeakTable,
/// and preserves exact COM filtering rules for blocks and lengths.
/// </summary>
public sealed class AutoCadReadProvider : ICadReadProvider
{
    private readonly SynchronizationContext? _uiContext;
    private readonly ConditionalWeakTable<Document, StrongBox<string>> _docIds = new();

    public string SessionId { get; }
    public int ProcessId { get; }
    public string AcadVersion { get; }

    public AutoCadReadProvider(SynchronizationContext? uiContext)
    {
        _uiContext = uiContext;
        SessionId = Guid.NewGuid().ToString("N");
        ProcessId = Environment.ProcessId;
        AcadVersion = Application.GetSystemVariable("ACADVER")?.ToString() ?? "2027";
    }

    private string GetOrCreateDocumentId(Document doc)
    {
        return _docIds.GetValue(doc, _ => new StrongBox<string>(Guid.NewGuid().ToString("N"))).Value!;
    }

    private T RunOnUiThread<T>(Func<T> action)
    {
        if (_uiContext is null || SynchronizationContext.Current == _uiContext)
        {
            return action();
        }
        Exception? captured = null;
        T result = default!;
        _uiContext.Send(_ =>
        {
            try
            {
                result = action();
            }
            catch (Exception ex)
            {
                captured = ex;
            }
        }, null);
        if (captured is not null)
        {
            throw captured;
        }
        return result;
    }

    private Document RequireActiveDocument(string? expectedDocumentId, out string actualDocId)
    {
        var doc = Application.DocumentManager.MdiActiveDocument
            ?? throw new CadBridgeException(
                BridgeConstants.ErrNoActiveDocument,
                "NO_ACTIVE_DOCUMENT",
                "Không có bản vẽ DWG nào đang mở.");

        var cmdActive = Convert.ToInt32(Application.GetSystemVariable("CMDACTIVE"));
        if (cmdActive > 0)
        {
            throw new CadBridgeException(
                BridgeConstants.ErrAcadBusy,
                "ACAD_BUSY",
                "AutoCAD đang chạy dở lệnh (CMDACTIVE > 0). Hãy nhấn Esc rồi thử lại.");
        }

        actualDocId = GetOrCreateDocumentId(doc);
        if (!string.IsNullOrEmpty(expectedDocumentId) && actualDocId != expectedDocumentId)
        {
            throw new CadBridgeException(
                BridgeConstants.ErrDocMismatch,
                "DOC_MISMATCH",
                $"Bản vẽ đang active đã thay đổi ({expectedDocumentId} != {actualDocId}).");
        }
        return doc;
    }

    public PingResult Ping()
    {
        return RunOnUiThread(() =>
        {
            var doc = Application.DocumentManager.MdiActiveDocument;
            var docId = doc is not null ? GetOrCreateDocumentId(doc) : null;
            return new PingResult(SessionId, docId, ProcessId, AcadVersion, ReadOnly: true);
        });
    }

    public DrawingStateResult GetDrawingState(string? expectedDocumentId)
    {
        return RunOnUiThread(() =>
        {
            var doc = RequireActiveDocument(expectedDocumentId, out var docId);
            var db = doc.Database;
            var insunits = Convert.ToInt32(db.Insunits);
            var unitInfo = InsunitsHelper.Resolve(insunits);

            using var tr = db.TransactionManager.StartTransaction();
            var layers = new List<LayerDto>();
            var lt = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
            foreach (ObjectId lid in lt)
            {
                var lr = (LayerTableRecord)tr.GetObject(lid, OpenMode.ForRead);
                layers.Add(new LayerDto(lr.Name, lr.Color.ColorIndex, !lr.IsOff, lr.IsFrozen));
            }

            var activeLayer = ((LayerTableRecord)tr.GetObject(db.Clayer, OpenMode.ForRead)).Name;
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var blockNames = new List<string>();
            foreach (ObjectId bid in bt)
            {
                var btr = (BlockTableRecord)tr.GetObject(bid, OpenMode.ForRead);
                if (!btr.IsLayout && !btr.IsFromExternalReference && !btr.Name.StartsWith('*'))
                {
                    blockNames.Add(btr.Name);
                }
            }
            blockNames.Sort(StringComparer.Ordinal);

            var ms = (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], OpenMode.ForRead);
            var msCount = 0;
            foreach (ObjectId _ in ms) msCount++;

            var selCount = 0;
            var implied = doc.Editor.SelectImplied();
            if (implied.Status == Autodesk.AutoCAD.EditorInput.PromptStatus.OK && implied.Value is not null)
            {
                selCount = implied.Value.Count;
            }

            tr.Commit();
            return new DrawingStateResult(
                SessionId, docId, doc.Name, activeLayer,
                unitInfo.Insunits, unitInfo.UnitName, unitInfo.UnitStatus,
                layers, blockNames, msCount, selCount);
        });
    }

    public BlockCountResult CountBlocks(string? expectedDocumentId, string? blockNameFilter)
    {
        return RunOnUiThread(() =>
        {
            var doc = RequireActiveDocument(expectedDocumentId, out var docId);
            var db = doc.Database;
            var unitInfo = InsunitsHelper.Resolve(Convert.ToInt32(db.Insunits));
            var needle = string.IsNullOrEmpty(blockNameFilter) ? null : blockNameFilter.ToLowerInvariant();
            var counts = new Dictionary<string, int>(StringComparer.Ordinal);

            using var tr = db.TransactionManager.StartTransaction();
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var ms = (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], OpenMode.ForRead);

            // Top-level ModelSpace BlockReferences only (no nested double counting, skip xrefs & '*')
            foreach (ObjectId id in ms)
            {
                if (tr.GetObject(id, OpenMode.ForRead) is not BlockReference br) continue;
                var btrId = br.IsDynamicBlock ? br.DynamicBlockTableRecord : br.BlockTableRecord;
                var btr = (BlockTableRecord)tr.GetObject(btrId, OpenMode.ForRead);
                if (btr.IsFromExternalReference) continue;
                var name = btr.Name;
                if (name.StartsWith('*')) continue;
                if (needle is not null && !name.ToLowerInvariant().Contains(needle)) continue;
                counts[name] = counts.TryGetValue(name, out var c) ? c + 1 : 1;
            }

            tr.Commit();
            var sorted = counts
                .OrderByDescending(kv => kv.Value)
                .ThenBy(kv => kv.Key, StringComparer.Ordinal)
                .Select(kv => new BlockCountDto(kv.Key, kv.Value))
                .ToList();

            return new BlockCountResult(SessionId, docId, unitInfo.Insunits, unitInfo.UnitName, unitInfo.UnitStatus, sorted);
        });
    }

    public LengthSummaryResult SumLengthsByLayer(string? expectedDocumentId, string? layerFilter)
    {
        return RunOnUiThread(() =>
        {
            var doc = RequireActiveDocument(expectedDocumentId, out var docId);
            var db = doc.Database;
            var unitInfo = InsunitsHelper.Resolve(Convert.ToInt32(db.Insunits));
            var needle = string.IsNullOrEmpty(layerFilter) ? null : layerFilter.ToLowerInvariant();
            var grouped = new Dictionary<string, (int Count, double Total)>(StringComparer.Ordinal);

            using var tr = db.TransactionManager.StartTransaction();
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var ms = (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], OpenMode.ForRead);

            // Match COM rules: Line, Polyline (LWPOLYLINE), Polyline2d (POLYLINE)
            foreach (ObjectId id in ms)
            {
                var obj = tr.GetObject(id, OpenMode.ForRead);
                if (obj is not Entity ent) continue;
                double len;
                switch (obj)
                {
                    case Line line:
                        len = line.Length;
                        break;
                    case Polyline pl:
                        len = pl.Length;
                        break;
                    case Polyline2d pl2:
                        len = pl2.Length;
                        break;
                    default:
                        continue;
                }

                var layer = ent.Layer;
                if (needle is not null && !layer.ToLowerInvariant().Contains(needle)) continue;
                var cur = grouped.TryGetValue(layer, out var existing) ? existing : (0, 0.0);
                grouped[layer] = (cur.Count + 1, cur.Total + len);
            }

            tr.Commit();
            var sorted = grouped
                .OrderBy(kv => kv.Key, StringComparer.Ordinal)
                .Select(kv => new LengthSummaryDto(kv.Key, kv.Value.Count, Math.Round(kv.Value.Total, 2)))
                .ToList();

            return new LengthSummaryResult(SessionId, docId, unitInfo.Insunits, unitInfo.UnitName, unitInfo.UnitStatus, sorted);
        });
    }
}
