using System.Text;
using System.Text.Json;

namespace Gaumine.CadBridge.Core;

/// <summary>
/// JSON-RPC 2.0 dispatcher supporting read-only L0 and optional typed atomic L1 writes.
/// Validates framing size, protocol version, method allowlist, non-empty session_id,
/// and non-empty document_id on all drawing commands.
/// </summary>
public sealed class BridgeDispatcher
{
    private readonly ICadReadProvider _provider;
    private readonly ICadWriteProvider? _writeProvider;
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        WriteIndented = false,
    };

    public BridgeDispatcher(ICadReadProvider provider, ICadWriteProvider? writeProvider = null)
    {
        _provider = provider ?? throw new ArgumentNullException(nameof(provider));
        _writeProvider = writeProvider;
    }

    public string HandleLine(string rawLine)
    {
        if (Encoding.UTF8.GetByteCount(rawLine) > BridgeConstants.MaxMessageBytes)
        {
            return BuildError(null, BridgeConstants.ErrPayloadTooLarge, "PAYLOAD_TOO_LARGE",
                "Request exceeds 10 MB limit.");
        }

        JsonDocument doc;
        try
        {
            doc = JsonDocument.Parse(rawLine);
        }
        catch (JsonException ex)
        {
            return BuildError(null, BridgeConstants.ErrParseError, "MALFORMED_JSON",
                $"Invalid JSON: {ex.Message}");
        }

        using (doc)
        {
            var root = doc.RootElement;
            if (root.ValueKind != JsonValueKind.Object)
            {
                return BuildError(null, BridgeConstants.ErrInvalidRequest, "INVALID_REQUEST",
                    "JSON-RPC request must be an object.");
            }

            string? id = root.TryGetProperty("id", out var idEl) && idEl.ValueKind == JsonValueKind.String
                ? idEl.GetString()
                : null;
            if (string.IsNullOrWhiteSpace(id))
            {
                return BuildError(null, BridgeConstants.ErrInvalidRequest, "ID_MISSING",
                    "Missing or empty 'id' (request_id).");
            }

            var jsonrpc = root.TryGetProperty("jsonrpc", out var jrEl) ? jrEl.GetString() : null;
            if (jsonrpc != "2.0")
            {
                return BuildError(id, BridgeConstants.ErrInvalidRequest, "INVALID_REQUEST",
                    "Field 'jsonrpc' must be '2.0'.");
            }

            var version = root.TryGetProperty("protocol_version", out var vEl) ? vEl.GetString() : null;
            if (version != BridgeConstants.ProtocolVersion)
            {
                return BuildError(id, BridgeConstants.ErrProtocolMismatch, "PROTOCOL_MISMATCH",
                    $"Expected protocol_version '{BridgeConstants.ProtocolVersion}', got '{version}'.");
            }

            var method = root.TryGetProperty("method", out var mEl) ? mEl.GetString() : null;
            if (string.IsNullOrWhiteSpace(method))
            {
                return BuildError(id, BridgeConstants.ErrInvalidRequest, "INVALID_REQUEST",
                    "Missing 'method'.");
            }

            var isReadMethod = BridgeConstants.AllowedMethods.Contains(method);
            var isWriteMethod = _writeProvider is not null && BridgeConstants.AllowedWriteMethods.Contains(method);
            if (!isReadMethod && !isWriteMethod)
            {
                return BuildError(id, BridgeConstants.ErrReadOnlyV0, "READ_ONLY_V0",
                    $"Method '{method}' is not allowed in read-only L0 V0.");
            }

            // Enforce non-empty matching session_id for all non-ping commands
            string? reqSession = root.TryGetProperty("session_id", out var sEl) && sEl.ValueKind == JsonValueKind.String
                ? sEl.GetString()
                : null;
            if (method != "cad.ping" && (string.IsNullOrWhiteSpace(reqSession) || reqSession != _provider.SessionId))
            {
                return BuildError(id, BridgeConstants.ErrSessionMismatch, "SESSION_MISMATCH",
                    $"Session mismatch or missing: expected '{_provider.SessionId}', got '{reqSession}'.");
            }

            // Enforce non-empty document_id on every drawing command (except ping and list_open_documents)
            var requiresDocId = method != "cad.ping" && method != "cad.list_open_documents";
            string? expectedDocId = root.TryGetProperty("document_id", out var dEl) && dEl.ValueKind == JsonValueKind.String
                ? dEl.GetString()
                : null;
            if (requiresDocId && string.IsNullOrWhiteSpace(expectedDocId))
            {
                return BuildError(id, BridgeConstants.ErrDocMismatch, "DOC_ID_MISSING",
                    $"Missing or empty 'document_id' for '{method}'.");
            }

            var hasParams = root.TryGetProperty("params", out var paramsEl) && paramsEl.ValueKind == JsonValueKind.Object;

            try
            {
                object result = method switch
                {
                    "cad.ping" => _writeProvider is null
                        ? _provider.Ping()
                        : _provider.Ping() with { ReadOnly = false, BridgeLevel = "L1" },
                    "cad.get_drawing_state" => _provider.GetDrawingState(expectedDocId!),
                    "cad.count_blocks" => _provider.CountBlocks(
                        expectedDocId!,
                        GetOptionalString(paramsEl, hasParams, "block_name_filter")),
                    "cad.sum_lengths_by_layer" => _provider.SumLengthsByLayer(
                        expectedDocId!,
                        GetOptionalString(paramsEl, hasParams, "layer_filter")),
                    "cad.list_open_documents" => _provider.ListOpenDocuments(),
                    "cad.pick_point" => DispatchPickPoint(_provider, expectedDocId!, paramsEl, hasParams),
                    "cad.pick_polyline_points" => DispatchPickPolylinePoints(_provider, expectedDocId!, paramsEl, hasParams),
                    "cad.inspect_qa_issues" => _provider.InspectQaIssues(expectedDocId!),
                    "cad.ensure_layer" => _writeProvider!.EnsureLayer(
                        expectedDocId!,
                        GetRequiredString(paramsEl, hasParams, "name"),
                        GetOptionalInt(paramsEl, hasParams, "color_index", 7),
                        GetOptionalBool(paramsEl, hasParams, "set_active", true)),
                    "cad.add_line" => DispatchAddLine(_writeProvider!, expectedDocId!, paramsEl, hasParams),
                    "cad.add_polyline" => DispatchAddPolyline(_writeProvider!, expectedDocId!, paramsEl, hasParams),
                    "cad.add_text" => DispatchAddText(_writeProvider!, expectedDocId!, paramsEl, hasParams),
                    "cad.begin_undo_group" => _writeProvider!.BeginUndoGroup(
                        expectedDocId!,
                        GetOptionalString(paramsEl, hasParams, "label")),
                    "cad.end_undo_group" => _writeProvider!.EndUndoGroup(expectedDocId!),
                    _ => throw new CadBridgeException(BridgeConstants.ErrReadOnlyV0, "READ_ONLY_V0", "Method denied."),
                };

                var response = new Dictionary<string, object?>
                {
                    ["jsonrpc"] = "2.0",
                    ["id"] = id,
                    ["protocol_version"] = BridgeConstants.ProtocolVersion,
                    ["result"] = result,
                };
                return JsonSerializer.Serialize(response, JsonOptions);
            }
            catch (CadBridgeException ex)
            {
                return BuildError(id, ex.RpcCode, ex.Code, ex.Message);
            }
            catch (Exception ex)
            {
                return BuildError(id, BridgeConstants.ErrInternal, "INTERNAL_ERROR", ex.Message);
            }
        }
    }

    private static PickPointResult DispatchPickPoint(
        ICadReadProvider provider, string docId, JsonElement paramsEl, bool hasParams)
    {
        var prompt = GetOptionalString(paramsEl, hasParams, "prompt") ?? "Pick point: ";
        (double X, double Y)? basePoint = null;
        if (hasParams && paramsEl.TryGetProperty("base_point", out var bpEl) && bpEl.ValueKind != JsonValueKind.Null)
        {
            basePoint = ParsePoint2D(bpEl, "base_point");
        }
        return provider.PickPoint(docId, prompt, basePoint);
    }

    private static PickPolylineResult DispatchPickPolylinePoints(
        ICadReadProvider provider, string docId, JsonElement paramsEl, bool hasParams)
    {
        var prompt = GetOptionalString(paramsEl, hasParams, "prompt") ?? "Pick next point (Enter to finish): ";
        var startPoint = GetRequiredPoint2D(paramsEl, hasParams, "start_point");
        return provider.PickPolylinePoints(docId, prompt, startPoint);
    }

    private static WriteActionResult DispatchAddLine(
        ICadWriteProvider writer, string docId, JsonElement paramsEl, bool hasParams)
    {
        var (x1, y1) = GetRequiredPoint2D(paramsEl, hasParams, "start");
        var (x2, y2) = GetRequiredPoint2D(paramsEl, hasParams, "end");
        var layer = GetOptionalString(paramsEl, hasParams, "layer");
        return writer.AddLine(docId, x1, y1, x2, y2, layer);
    }

    private static WriteActionResult DispatchAddPolyline(
        ICadWriteProvider writer, string docId, JsonElement paramsEl, bool hasParams)
    {
        if (!hasParams || !paramsEl.TryGetProperty("points", out var ptsEl) || ptsEl.ValueKind != JsonValueKind.Array)
        {
            throw new CadBridgeException(BridgeConstants.ErrInvalidParams, "INVALID_PARAMS", "Missing array 'points'.");
        }
        var pts = new List<(double X, double Y)>();
        foreach (var item in ptsEl.EnumerateArray())
        {
            pts.Add(ParsePoint2D(item, "points[]"));
        }
        if (pts.Count < 2)
        {
            throw new CadBridgeException(BridgeConstants.ErrInvalidParams, "INVALID_PARAMS", "'points' requires at least 2 points.");
        }
        var closed = GetOptionalBool(paramsEl, hasParams, "closed", false);
        var width = GetOptionalDouble(paramsEl, hasParams, "constant_width", 0.0);
        var layer = GetOptionalString(paramsEl, hasParams, "layer");
        return writer.AddPolyline(docId, pts, closed, width, layer);
    }

    private static WriteActionResult DispatchAddText(
        ICadWriteProvider writer, string docId, JsonElement paramsEl, bool hasParams)
    {
        var text = GetRequiredString(paramsEl, hasParams, "text");
        var (x, y) = GetRequiredPoint2D(paramsEl, hasParams, "position");
        var height = GetOptionalDouble(paramsEl, hasParams, "height", 150.0);
        var layer = GetOptionalString(paramsEl, hasParams, "layer");
        var rotationDeg = GetOptionalDouble(paramsEl, hasParams, "rotation_deg", 0.0);
        return writer.AddText(docId, text, x, y, height, layer, rotationDeg);
    }

    private static string GetRequiredString(JsonElement obj, bool hasParams, string name)
    {
        if (!hasParams || !obj.TryGetProperty(name, out var el) || el.ValueKind != JsonValueKind.String)
            throw new CadBridgeException(BridgeConstants.ErrInvalidParams, "INVALID_PARAMS", $"Missing string '{name}'.");
        var value = el.GetString();
        if (string.IsNullOrWhiteSpace(value))
            throw new CadBridgeException(BridgeConstants.ErrInvalidParams, "INVALID_PARAMS", $"Field '{name}' cannot be empty.");
        return value;
    }

    private static string? GetOptionalString(JsonElement obj, bool hasParams, string name) =>
        hasParams && obj.TryGetProperty(name, out var el) && el.ValueKind == JsonValueKind.String
            ? el.GetString()
            : null;

    private static int GetOptionalInt(JsonElement obj, bool hasParams, string name, int fallback) =>
        hasParams && obj.TryGetProperty(name, out var el) && el.ValueKind == JsonValueKind.Number
            ? el.GetInt32()
            : fallback;

    private static bool GetOptionalBool(JsonElement obj, bool hasParams, string name, bool fallback) =>
        hasParams && obj.TryGetProperty(name, out var el) && (el.ValueKind == JsonValueKind.True || el.ValueKind == JsonValueKind.False)
            ? el.GetBoolean()
            : fallback;

    private static double GetOptionalDouble(JsonElement obj, bool hasParams, string name, double fallback) =>
        hasParams && obj.TryGetProperty(name, out var el) && el.ValueKind == JsonValueKind.Number
            ? el.GetDouble()
            : fallback;

    private static (double X, double Y) GetRequiredPoint2D(JsonElement obj, bool hasParams, string name)
    {
        if (!hasParams || !obj.TryGetProperty(name, out var el))
            throw new CadBridgeException(BridgeConstants.ErrInvalidParams, "INVALID_PARAMS", $"Missing point '{name}'.");
        return ParsePoint2D(el, name);
    }

    private static (double X, double Y) ParsePoint2D(JsonElement el, string name)
    {
        if (el.ValueKind != JsonValueKind.Array || el.GetArrayLength() < 2)
            throw new CadBridgeException(BridgeConstants.ErrInvalidParams, "INVALID_PARAMS", $"Point '{name}' must be [x, y].");
        var x = el[0];
        var y = el[1];
        if (x.ValueKind != JsonValueKind.Number || y.ValueKind != JsonValueKind.Number)
            throw new CadBridgeException(BridgeConstants.ErrInvalidParams, "INVALID_PARAMS", $"Point '{name}' coordinates must be numbers.");
        return (x.GetDouble(), y.GetDouble());
    }

    private static string BuildError(string? id, int rpcCode, string code, string message)
    {
        var response = new Dictionary<string, object?>
        {
            ["jsonrpc"] = "2.0",
            ["id"] = id,
            ["protocol_version"] = BridgeConstants.ProtocolVersion,
            ["error"] = new Dictionary<string, object?>
            {
                ["code"] = rpcCode,
                ["message"] = message,
                ["data"] = new Dictionary<string, object?> { ["code"] = code },
            },
        };
        return JsonSerializer.Serialize(response, JsonOptions);
    }
}
