namespace Gaumine.CadBridge.Core;

public static class BridgeConstants
{
    public const string ProtocolVersion = "1.0";
    public const int MaxMessageBytes = 10 * 1024 * 1024; // 10 MB

    public static readonly HashSet<string> AllowedMethods = new(StringComparer.Ordinal)
    {
        "cad.ping",
        "cad.get_drawing_state",
        "cad.count_blocks",
        "cad.sum_lengths_by_layer",
        "cad.list_open_documents",
        "cad.pick_point",
        "cad.pick_polyline_points",
        "cad.inspect_qa_issues",
    };

    public static readonly HashSet<string> AllowedWriteMethods = new(StringComparer.Ordinal)
    {
        "cad.ensure_layer",
        "cad.add_line",
        "cad.add_polyline",
        "cad.add_text",
        "cad.begin_undo_group",
        "cad.end_undo_group",
    };

    // JSON-RPC error codes
    public const int ErrParseError = -32700;
    public const int ErrInvalidRequest = -32600;
    public const int ErrMethodNotFound = -32601;
    public const int ErrInvalidParams = -32602;
    public const int ErrReadOnlyV0 = -32010;
    public const int ErrProtocolMismatch = -32011;
    public const int ErrSessionMismatch = -32012;
    public const int ErrDocMismatch = -32013;
    public const int ErrNoActiveDocument = -32014;
    public const int ErrAcadBusy = -32020;
    public const int ErrPayloadTooLarge = -32021;
    public const int ErrUiThreadUnavailable = -32022;
    public const int ErrRequestExpired = -32023;
    public const int ErrInternal = -32603;
}

public sealed record UnitInfo(
    int Insunits,
    string UnitName,
    string UnitStatus,
    double? FactorToMm
);

public static class InsunitsHelper
{
    private static readonly Dictionary<int, (string Name, double? FactorToMm)> Map = new()
    {
        [0] = ("Unitless", null),
        [1] = ("Inches", 25.4),
        [2] = ("Feet", 304.8),
        [3] = ("Miles", 1_609_344.0),
        [4] = ("Millimeters", 1.0),
        [5] = ("Centimeters", 10.0),
        [6] = ("Meters", 1000.0),
        [7] = ("Kilometers", 1_000_000.0),
        [8] = ("Microinches", 0.0000254),
        [9] = ("Mils", 0.0254),
        [10] = ("Yards", 914.4),
        [14] = ("Decimeters", 100.0),
    };

    /// <summary>
    /// Resolve AutoCAD INSUNITS without ever assuming unknown units are millimeters.
    /// </summary>
    public static UnitInfo Resolve(int insunits)
    {
        if (Map.TryGetValue(insunits, out var info) && info.FactorToMm is not null)
        {
            return new UnitInfo(insunits, info.Name, "KNOWN", info.FactorToMm);
        }
        var name = Map.TryGetValue(insunits, out var fallback) ? fallback.Name : "Unknown";
        return new UnitInfo(insunits, name, "UNKNOWN", null);
    }
}

public sealed record LayerDto(string Name, int ColorIndex, bool IsOn, bool IsFrozen);
public sealed record BlockCountDto(string Name, int Count);
public sealed record LengthSummaryDto(string Layer, int EntityCount, double TotalLength);

public sealed record PingResult(
    string SessionId,
    string? DocumentId,
    int ProcessId,
    string AcadVersion,
    bool ReadOnly,
    string BridgeLevel = "L0"
);

public sealed record WriteActionResult(
    string SessionId,
    string DocumentId,
    bool Ok,
    string Message,
    string? Handle = null
);

public sealed record DrawingStateResult(
    string SessionId,
    string DocumentId,
    string DrawingName,
    string ActiveLayer,
    int Insunits,
    string UnitName,
    string UnitStatus,
    IReadOnlyList<LayerDto> Layers,
    IReadOnlyList<string> BlockNames,
    int ModelspaceCount,
    int SelectionCount
);

public sealed record BlockCountResult(
    string SessionId,
    string DocumentId,
    int Insunits,
    string UnitName,
    string UnitStatus,
    IReadOnlyList<BlockCountDto> Blocks
);

public sealed record LengthSummaryResult(
    string SessionId,
    string DocumentId,
    int Insunits,
    string UnitName,
    string UnitStatus,
    IReadOnlyList<LengthSummaryDto> Lengths
);

public sealed record OpenDocumentsResult(
    string SessionId,
    string? ActiveDocumentId,
    IReadOnlyList<string> Documents
);

public sealed record PickPointResult(
    string SessionId,
    string DocumentId,
    bool Cancelled,
    double[]? Point
);

public sealed record PickPolylineResult(
    string SessionId,
    string DocumentId,
    bool Cancelled,
    IReadOnlyList<double[]> Points
);

public sealed record QaIssuesResult(
    string SessionId,
    string DocumentId,
    int DimOverrideCount,
    IReadOnlyList<string> DimOverrideSamples,
    int NonBylayerCount,
    IReadOnlyList<string> NonBylayerSamples,
    int DuplicateBlockCount,
    IReadOnlyList<string> DuplicateBlockSamples
);

public sealed class CadBridgeException : Exception
{
    public int RpcCode { get; }
    public string Code { get; }

    public CadBridgeException(int rpcCode, string code, string message) : base(message)
    {
        RpcCode = rpcCode;
        Code = code;
    }
}

/// <summary>
/// Marshals AutoCAD API work strictly onto the AutoCAD main UI thread with deadline checks.
/// Never executes directly on a background pipe thread when UI context is unavailable.
/// </summary>
public interface IUiThreadDispatcher
{
    bool IsAvailable { get; }
    T Invoke<T>(Func<T> action, TimeSpan timeout);
}

public interface ICadReadProvider
{
    string SessionId { get; }
    int ProcessId { get; }
    string AcadVersion { get; }

    PingResult Ping();
    DrawingStateResult GetDrawingState(string expectedDocumentId);
    BlockCountResult CountBlocks(string expectedDocumentId, string? blockNameFilter);
    LengthSummaryResult SumLengthsByLayer(string expectedDocumentId, string? layerFilter);
    OpenDocumentsResult ListOpenDocuments();
    PickPointResult PickPoint(string expectedDocumentId, string prompt, (double X, double Y)? basePoint);
    PickPolylineResult PickPolylinePoints(string expectedDocumentId, string prompt, (double X, double Y) startPoint);
    QaIssuesResult InspectQaIssues(string expectedDocumentId);
}

/// <summary>
/// Typed, atomic L1 write operations bound strictly to the expected document_id.
/// No raw command execution is permitted at L1.
/// </summary>
public interface ICadWriteProvider
{
    WriteActionResult EnsureLayer(string expectedDocumentId, string name, int colorIndex, bool setActive);
    WriteActionResult AddLine(string expectedDocumentId, double x1, double y1, double x2, double y2, string? layer);
    WriteActionResult AddPolyline(
        string expectedDocumentId,
        IReadOnlyList<(double X, double Y)> points,
        bool closed,
        double constantWidth,
        string? layer);
    WriteActionResult AddText(
        string expectedDocumentId,
        string text,
        double x,
        double y,
        double height,
        string? layer,
        double rotationDeg);
    WriteActionResult BeginUndoGroup(string expectedDocumentId, string? label);
    WriteActionResult EndUndoGroup(string expectedDocumentId);
}
