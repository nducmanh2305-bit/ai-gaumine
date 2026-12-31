using System.Collections.Concurrent;
using System.Runtime.CompilerServices;
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Geometry;
using Gaumine.CadBridge.Core;

namespace Gaumine.CadBridge.Plugin;

/// <summary>
/// Marshals execution strictly onto AutoCAD's main UI thread via Application.Idle.
/// Works even when SynchronizationContext.Current is null during NETLOAD Initialize().
/// Enforces deadline expiry so expired requests never execute on AutoCAD's thread.
/// </summary>
public sealed class IdleUiThreadDispatcher : IUiThreadDispatcher, IDisposable
{
    private readonly ConcurrentQueue<Action> _queue = new();
    private readonly int _uiThreadId;
    private bool _disposed;

    public bool IsAvailable => !_disposed;

    public IdleUiThreadDispatcher(int uiThreadId)
    {
        _uiThreadId = uiThreadId;
        Application.Idle += OnApplicationIdle;
    }

    private void OnApplicationIdle(object? sender, EventArgs e)
    {
        while (_queue.TryDequeue(out var work))
        {
            work();
        }
    }

    public T Invoke<T>(Func<T> action, TimeSpan timeout)
    {
        if (_disposed)
        {
            throw new CadBridgeException(
                BridgeConstants.ErrUiThreadUnavailable,
                "UI_THREAD_UNAVAILABLE",
                "IdleUiThreadDispatcher đã bị hủy.");
        }

        if (Environment.CurrentManagedThreadId == _uiThreadId)
        {
            return action();
        }

        var tcs = new TaskCompletionSource<T>(TaskCreationOptions.RunContinuationsAsynchronously);
        var expired = 0;

        _queue.Enqueue(() =>
        {
            // Never run AutoCAD API if the request already expired while waiting
            if (Volatile.Read(ref expired) != 0)
            {
                return;
            }
            try
            {
                tcs.TrySetResult(action());
            }
            catch (Exception ex)
            {
                tcs.TrySetException(ex);
            }
        });

        if (!tcs.Task.Wait(timeout))
        {
            Interlocked.Exchange(ref expired, 1);
            throw new CadBridgeException(
                BridgeConstants.ErrRequestExpired,
                "REQUEST_EXPIRED",
                $"Luồng chính AutoCAD bận hoặc quá thời hạn ({timeout.TotalSeconds:0.#}s); đã hủy thực thi.");
        }

        return tcs.Task.GetAwaiter().GetResult();
    }

    public void Dispose()
    {
        if (_disposed) return;
        _disposed = true;
        Application.Idle -= OnApplicationIdle;
    }
}

/// <summary>
/// Marshals execution strictly onto the captured AutoCAD UI SynchronizationContext.
/// Refuses to execute if context is missing or request deadline expires before start.
/// </summary>
public sealed class SyncContextUiDispatcher : IUiThreadDispatcher
{
    private readonly SynchronizationContext? _uiContext;
    private readonly int _uiThreadId;

    public bool IsAvailable => _uiContext is not null;

    public SyncContextUiDispatcher(SynchronizationContext? uiContext, int uiThreadId)
    {
        _uiContext = uiContext;
        _uiThreadId = uiThreadId;
    }

    public T Invoke<T>(Func<T> action, TimeSpan timeout)
    {
        if (_uiContext is null)
        {
            throw new CadBridgeException(
                BridgeConstants.ErrUiThreadUnavailable,
                "UI_THREAD_UNAVAILABLE",
                "Không có SynchronizationContext của luồng chính AutoCAD; từ chối chạy API sai luồng.");
        }

        if (Environment.CurrentManagedThreadId == _uiThreadId)
        {
            return action();
        }

        var tcs = new TaskCompletionSource<T>(TaskCreationOptions.RunContinuationsAsynchronously);
        var expired = 0;

        _uiContext.Post(_ =>
        {
            // Never run AutoCAD API if the request already expired while waiting
            if (Volatile.Read(ref expired) != 0)
            {
                return;
            }
            try
            {
                tcs.TrySetResult(action());
            }
            catch (Exception ex)
            {
                tcs.TrySetException(ex);
            }
        }, null);

        if (!tcs.Task.Wait(timeout))
        {
            Interlocked.Exchange(ref expired, 1);
            throw new CadBridgeException(
                BridgeConstants.ErrRequestExpired,
                "REQUEST_EXPIRED",
                $"Luồng chính AutoCAD bận hoặc quá thời hạn ({timeout.TotalSeconds:0.#}s); đã hủy thực thi.");
        }

        return tcs.Task.GetAwaiter().GetResult();
    }
}

/// <summary>
/// Read-only L0 AutoCAD .NET provider.
/// Always marshals calls onto AutoCAD's main UI thread via IUiThreadDispatcher,
/// rejects calls when UI context is missing or expired, tracks unique document_id
/// per open Document instance via ConditionalWeakTable, and preserves COM rules.
/// </summary>
public sealed class AutoCadReadProvider : ICadReadProvider
{
    private readonly IUiThreadDispatcher _uiDispatcher;
    private readonly ConditionalWeakTable<Document, StrongBox<string>> _docIds = new();

    private static readonly TimeSpan PingTimeout = TimeSpan.FromSeconds(3);
    private static readonly TimeSpan StateTimeout = TimeSpan.FromSeconds(5);
    private static readonly TimeSpan QueryTimeout = TimeSpan.FromSeconds(15);

    public string SessionId { get; }
    public int ProcessId { get; }
    public string AcadVersion { get; }

    public AutoCadReadProvider(IUiThreadDispatcher uiDispatcher)
    {
        _uiDispatcher = uiDispatcher ?? throw new ArgumentNullException(nameof(uiDispatcher));
        if (!_uiDispatcher.IsAvailable)
        {
            throw new CadBridgeException(
                BridgeConstants.ErrUiThreadUnavailable,
                "UI_THREAD_UNAVAILABLE",
                "Thiếu SynchronizationContext của luồng chính AutoCAD khi khởi tạo AutoCadReadProvider.");
        }
        SessionId = Guid.NewGuid().ToString("N");
        ProcessId = Environment.ProcessId;
        AcadVersion = Application.GetSystemVariable("ACADVER")?.ToString() ?? "2027";
    }

    private string GetOrCreateDocumentId(Document doc)
    {
        return _docIds.GetValue(doc, _ => new StrongBox<string>(Guid.NewGuid().ToString("N"))).Value!;
    }

    internal Document RequireActiveDocument(string expectedDocumentId, out string actualDocId)
    {
        if (string.IsNullOrWhiteSpace(expectedDocumentId))
        {
            throw new CadBridgeException(
                BridgeConstants.ErrDocMismatch,
                "DOC_ID_MISSING",
                "Thiếu hoặc rỗng document_id khi đọc bản vẽ.");
        }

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
        if (actualDocId != expectedDocumentId)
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
        return _uiDispatcher.Invoke(() =>
        {
            var doc = Application.DocumentManager.MdiActiveDocument;
            var docId = doc is not null ? GetOrCreateDocumentId(doc) : null;
            return new PingResult(SessionId, docId, ProcessId, AcadVersion, ReadOnly: true);
        }, PingTimeout);
    }

    public DrawingStateResult GetDrawingState(string expectedDocumentId)
    {
        return _uiDispatcher.Invoke(() =>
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
        }, StateTimeout);
    }

    public BlockCountResult CountBlocks(string expectedDocumentId, string? blockNameFilter)
    {
        return _uiDispatcher.Invoke(() =>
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
        }, QueryTimeout);
    }

    public LengthSummaryResult SumLengthsByLayer(string expectedDocumentId, string? layerFilter)
    {
        return _uiDispatcher.Invoke(() =>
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
                grouped[layer] = (cur.Item1 + 1, cur.Item2 + len);
            }

            tr.Commit();
            var sorted = grouped
                .OrderBy(kv => kv.Key, StringComparer.Ordinal)
                .Select(kv => new LengthSummaryDto(kv.Key, kv.Value.Count, Math.Round(kv.Value.Total, 2)))
                .ToList();

            return new LengthSummaryResult(SessionId, docId, unitInfo.Insunits, unitInfo.UnitName, unitInfo.UnitStatus, sorted);
        }, QueryTimeout);
    }

    public OpenDocumentsResult ListOpenDocuments()
    {
        return _uiDispatcher.Invoke(() =>
        {
            var docs = new List<string>();
            foreach (Document doc in Application.DocumentManager)
            {
                if (!string.IsNullOrWhiteSpace(doc.Name))
                {
                    docs.Add(doc.Name);
                }
            }
            var active = Application.DocumentManager.MdiActiveDocument;
            var activeId = active is not null ? GetOrCreateDocumentId(active) : null;
            return new OpenDocumentsResult(SessionId, activeId, docs);
        }, StateTimeout);
    }

    public PickPointResult PickPoint(string expectedDocumentId, string prompt, (double X, double Y)? basePoint)
    {
        return _uiDispatcher.Invoke(() =>
        {
            var doc = RequireActiveDocument(expectedDocumentId, out var docId);
            var opts = new PromptPointOptions($"\n{prompt}")
            {
                AllowNone = true,
            };
            if (basePoint is not null)
            {
                opts.UseBasePoint = true;
                opts.BasePoint = new Point3d(basePoint.Value.X, basePoint.Value.Y, 0.0);
            }
            var res = doc.Editor.GetPoint(opts);
            if (res.Status != PromptStatus.OK)
            {
                return new PickPointResult(SessionId, docId, Cancelled: true, Point: null);
            }
            return new PickPointResult(
                SessionId,
                docId,
                Cancelled: false,
                Point: new[] { res.Value.X, res.Value.Y });
        }, TimeSpan.FromSeconds(60));
    }

    public PickPolylineResult PickPolylinePoints(string expectedDocumentId, string prompt, (double X, double Y) startPoint)
    {
        return _uiDispatcher.Invoke(() =>
        {
            var doc = RequireActiveDocument(expectedDocumentId, out var docId);
            var points = new List<double[]>();
            var last = new Point3d(startPoint.X, startPoint.Y, 0.0);

            while (true)
            {
                var opts = new PromptPointOptions($"\n{prompt}")
                {
                    AllowNone = true,
                    UseBasePoint = true,
                    BasePoint = last,
                };
                var res = doc.Editor.GetPoint(opts);
                if (res.Status != PromptStatus.OK)
                {
                    break;
                }
                last = res.Value;
                points.Add(new[] { last.X, last.Y });
            }

            return new PickPolylineResult(
                SessionId,
                docId,
                Cancelled: points.Count == 0,
                Points: points);
        }, TimeSpan.FromSeconds(120));
    }

    public QaIssuesResult InspectQaIssues(string expectedDocumentId)
    {
        return _uiDispatcher.Invoke(() =>
        {
            const int maxSamples = 10;
            var doc = RequireActiveDocument(expectedDocumentId, out var docId);
            var db = doc.Database;

            var dimOverrideCount = 0;
            var dimOverrideSamples = new List<string>();
            var nonBylayerCount = 0;
            var nonBylayerSamples = new List<string>();
            var blockLocations = new Dictionary<(string Name, double X, double Y), int>();

            using var tr = db.TransactionManager.StartTransaction();
            var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
            var ms = (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], OpenMode.ForRead);

            foreach (ObjectId id in ms)
            {
                if (tr.GetObject(id, OpenMode.ForRead) is not Entity ent) continue;

                // 1. Dimension text overrides
                if (ent is Dimension dim)
                {
                    var overrideText = dim.DimensionText?.Trim() ?? string.Empty;
                    if (!string.IsNullOrEmpty(overrideText) && overrideText != "<>")
                    {
                        dimOverrideCount++;
                        if (dimOverrideSamples.Count < maxSamples)
                        {
                            dimOverrideSamples.Add($"{dim.Layer}: '{overrideText}'");
                        }
                    }
                }

                // 2. Non-ByLayer entity color
                if (!ent.Color.IsByLayer)
                {
                    nonBylayerCount++;
                    if (nonBylayerSamples.Count < maxSamples)
                    {
                        nonBylayerSamples.Add($"{ent.GetType().Name}@{ent.Layer} (ACI {ent.ColorIndex})");
                    }
                }

                // 3. Duplicate BlockReferences at identical (name, round(x,1), round(y,1))
                if (ent is BlockReference br)
                {
                    var btrId = br.IsDynamicBlock ? br.DynamicBlockTableRecord : br.BlockTableRecord;
                    var btr = (BlockTableRecord)tr.GetObject(btrId, OpenMode.ForRead);
                    if (!btr.IsFromExternalReference && !btr.Name.StartsWith('*'))
                    {
                        var key = (btr.Name, Math.Round(br.Position.X, 1), Math.Round(br.Position.Y, 1));
                        blockLocations[key] = blockLocations.TryGetValue(key, out var c) ? c + 1 : 1;
                    }
                }
            }

            tr.Commit();

            var duplicateBlockCount = 0;
            var duplicateBlockSamples = new List<string>();
            foreach (var kv in blockLocations.OrderBy(k => k.Key.Name, StringComparer.Ordinal).ThenBy(k => k.Key.X).ThenBy(k => k.Key.Y))
            {
                if (kv.Value > 1)
                {
                    duplicateBlockCount += kv.Value - 1;
                    if (duplicateBlockSamples.Count < maxSamples)
                    {
                        duplicateBlockSamples.Add($"{kv.Key.Name} @ ({kv.Key.X:0.0}, {kv.Key.Y:0.0}) x{kv.Value}");
                    }
                }
            }

            return new QaIssuesResult(
                SessionId,
                docId,
                dimOverrideCount,
                dimOverrideSamples,
                nonBylayerCount,
                nonBylayerSamples,
                duplicateBlockCount,
                duplicateBlockSamples);
        }, QueryTimeout);
    }
}
