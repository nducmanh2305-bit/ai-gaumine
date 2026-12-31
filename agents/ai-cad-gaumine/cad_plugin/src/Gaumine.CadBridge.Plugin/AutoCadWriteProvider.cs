using Autodesk.AutoCAD.Colors;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.Geometry;
using Gaumine.CadBridge.Core;

namespace Gaumine.CadBridge.Plugin;

/// <summary>
/// Typed, atomic L1 AutoCAD .NET write provider.
/// Runs strictly on AutoCAD's main UI thread inside LockDocument() + Transaction
/// so every call is atomic (1-step Undo) and bound to the expected document_id.
/// </summary>
public sealed class AutoCadWriteProvider : ICadWriteProvider
{
    private readonly AutoCadReadProvider _readProvider;
    private readonly IUiThreadDispatcher _uiDispatcher;
    private static readonly TimeSpan WriteTimeout = TimeSpan.FromSeconds(10);

    public AutoCadWriteProvider(AutoCadReadProvider readProvider, IUiThreadDispatcher uiDispatcher)
    {
        _readProvider = readProvider ?? throw new ArgumentNullException(nameof(readProvider));
        _uiDispatcher = uiDispatcher ?? throw new ArgumentNullException(nameof(uiDispatcher));
    }

    public WriteActionResult EnsureLayer(string expectedDocumentId, string name, int colorIndex, bool setActive)
    {
        return _uiDispatcher.Invoke(() =>
        {
            var doc = _readProvider.RequireActiveDocument(expectedDocumentId, out var actualDocId);
            var db = doc.Database;
            var safeColor = (short)Math.Clamp(colorIndex, 1, 255);

            using (doc.LockDocument())
            using (var tr = db.TransactionManager.StartTransaction())
            {
                var lt = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
                ObjectId layerId;
                var created = false;
                if (lt.Has(name))
                {
                    layerId = lt[name];
                }
                else
                {
                    lt.UpgradeOpen();
                    var ltr = new LayerTableRecord
                    {
                        Name = name,
                        Color = Color.FromColorIndex(ColorMethod.ByAci, safeColor),
                    };
                    layerId = lt.Add(ltr);
                    tr.AddNewlyCreatedDBObject(ltr, true);
                    created = true;
                }

                if (setActive)
                {
                    db.Clayer = layerId;
                }

                tr.Commit();
                var action = created ? "Đã tạo" : "Đã có";
                return new WriteActionResult(
                    _readProvider.SessionId,
                    actualDocId,
                    true,
                    $"{action} layer '{name}' (IPC L1).",
                    layerId.Handle.ToString());
            }
        }, WriteTimeout);
    }

    public WriteActionResult AddLine(
        string expectedDocumentId, double x1, double y1, double x2, double y2, string? layer)
    {
        return _uiDispatcher.Invoke(() =>
        {
            var doc = _readProvider.RequireActiveDocument(expectedDocumentId, out var actualDocId);
            var db = doc.Database;

            using (doc.LockDocument())
            using (var tr = db.TransactionManager.StartTransaction())
            {
                var btr = OpenModelSpaceForWrite(db, tr);
                var line = new Line(new Point3d(x1, y1, 0), new Point3d(x2, y2, 0));
                ApplyLayerIfPresent(db, tr, line, layer);
                var id = btr.AppendEntity(line);
                tr.AddNewlyCreatedDBObject(line, true);
                tr.Commit();

                return new WriteActionResult(
                    _readProvider.SessionId,
                    actualDocId,
                    true,
                    "Đã vẽ Line (IPC L1).",
                    id.Handle.ToString());
            }
        }, WriteTimeout);
    }

    public WriteActionResult AddPolyline(
        string expectedDocumentId,
        IReadOnlyList<(double X, double Y)> points,
        bool closed,
        double constantWidth,
        string? layer)
    {
        return _uiDispatcher.Invoke(() =>
        {
            var doc = _readProvider.RequireActiveDocument(expectedDocumentId, out var actualDocId);
            var db = doc.Database;

            using (doc.LockDocument())
            using (var tr = db.TransactionManager.StartTransaction())
            {
                var btr = OpenModelSpaceForWrite(db, tr);
                var pl = new Polyline();
                for (var i = 0; i < points.Count; i++)
                {
                    pl.AddVertexAt(i, new Point2d(points[i].X, points[i].Y), 0.0, 0.0, 0.0);
                }
                pl.Closed = closed;
                if (constantWidth > 0.0)
                {
                    pl.ConstantWidth = constantWidth;
                }
                ApplyLayerIfPresent(db, tr, pl, layer);
                var id = btr.AppendEntity(pl);
                tr.AddNewlyCreatedDBObject(pl, true);
                tr.Commit();

                return new WriteActionResult(
                    _readProvider.SessionId,
                    actualDocId,
                    true,
                    $"Đã vẽ Polyline {points.Count} đỉnh (IPC L1).",
                    id.Handle.ToString());
            }
        }, WriteTimeout);
    }

    public WriteActionResult AddText(
        string expectedDocumentId,
        string text,
        double x,
        double y,
        double height,
        string? layer,
        double rotationDeg)
    {
        return _uiDispatcher.Invoke(() =>
        {
            var doc = _readProvider.RequireActiveDocument(expectedDocumentId, out var actualDocId);
            var db = doc.Database;

            using (doc.LockDocument())
            using (var tr = db.TransactionManager.StartTransaction())
            {
                var btr = OpenModelSpaceForWrite(db, tr);
                var dbText = new DBText
                {
                    Position = new Point3d(x, y, 0),
                    TextString = text,
                    Height = height > 0 ? height : 150.0,
                    Rotation = rotationDeg * Math.PI / 180.0,
                };
                ApplyLayerIfPresent(db, tr, dbText, layer);
                var id = btr.AppendEntity(dbText);
                tr.AddNewlyCreatedDBObject(dbText, true);
                tr.Commit();

                return new WriteActionResult(
                    _readProvider.SessionId,
                    actualDocId,
                    true,
                    "Đã chèn Text (IPC L1).",
                    id.Handle.ToString());
            }
        }, WriteTimeout);
    }

    public WriteActionResult BeginUndoGroup(string expectedDocumentId, string? label)
    {
        return _uiDispatcher.Invoke(() =>
        {
            var doc = _readProvider.RequireActiveDocument(expectedDocumentId, out var actualDocId);
            using (doc.LockDocument())
            {
                dynamic acadDoc = doc.GetAcadDocument();
                acadDoc.StartUndoMark();
            }
            var tag = string.IsNullOrWhiteSpace(label) ? "AI_GAUMINE" : label.Trim();
            return new WriteActionResult(
                _readProvider.SessionId,
                actualDocId,
                true,
                $"Đã mở Undo Group '{tag}' (IPC L1).",
                null);
        }, WriteTimeout);
    }

    public WriteActionResult EndUndoGroup(string expectedDocumentId)
    {
        return _uiDispatcher.Invoke(() =>
        {
            var doc = _readProvider.RequireActiveDocument(expectedDocumentId, out var actualDocId);
            using (doc.LockDocument())
            {
                dynamic acadDoc = doc.GetAcadDocument();
                acadDoc.EndUndoMark();
            }
            return new WriteActionResult(
                _readProvider.SessionId,
                actualDocId,
                true,
                "Đã đóng Undo Group (IPC L1).",
                null);
        }, WriteTimeout);
    }

    private static BlockTableRecord OpenModelSpaceForWrite(Database db, Transaction tr)
    {
        var bt = (BlockTable)tr.GetObject(db.BlockTableId, OpenMode.ForRead);
        return (BlockTableRecord)tr.GetObject(bt[BlockTableRecord.ModelSpace], OpenMode.ForWrite);
    }

    private static void ApplyLayerIfPresent(Database db, Transaction tr, Entity entity, string? layer)
    {
        if (string.IsNullOrWhiteSpace(layer))
        {
            return;
        }
        var lt = (LayerTable)tr.GetObject(db.LayerTableId, OpenMode.ForRead);
        if (lt.Has(layer))
        {
            entity.LayerId = lt[layer];
        }
    }
}
