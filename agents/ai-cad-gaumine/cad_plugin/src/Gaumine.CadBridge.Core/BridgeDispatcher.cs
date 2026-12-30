using System.Text;
using System.Text.Json;

namespace Gaumine.CadBridge.Core;

/// <summary>
/// Pure JSON-RPC 2.0 read-only L0 dispatcher.
/// Validates framing size, protocol version, method allowlist, non-empty session_id,
/// and non-empty document_id on all drawing-read commands.
/// </summary>
public sealed class BridgeDispatcher
{
    private readonly ICadReadProvider _provider;
    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        WriteIndented = false,
    };

    public BridgeDispatcher(ICadReadProvider provider)
    {
        _provider = provider ?? throw new ArgumentNullException(nameof(provider));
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

            if (!BridgeConstants.AllowedMethods.Contains(method))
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

            // Enforce non-empty document_id on every drawing-read command
            string? expectedDocId = root.TryGetProperty("document_id", out var dEl) && dEl.ValueKind == JsonValueKind.String
                ? dEl.GetString()
                : null;
            if (method != "cad.ping" && string.IsNullOrWhiteSpace(expectedDocId))
            {
                return BuildError(id, BridgeConstants.ErrDocMismatch, "DOC_ID_MISSING",
                    $"Missing or empty 'document_id' for '{method}'.");
            }

            var hasParams = root.TryGetProperty("params", out var paramsEl) && paramsEl.ValueKind == JsonValueKind.Object;

            try
            {
                object result = method switch
                {
                    "cad.ping" => _provider.Ping(),
                    "cad.get_drawing_state" => _provider.GetDrawingState(expectedDocId!),
                    "cad.count_blocks" => _provider.CountBlocks(
                        expectedDocId!,
                        hasParams && paramsEl.TryGetProperty("block_name_filter", out var bf) && bf.ValueKind == JsonValueKind.String
                            ? bf.GetString()
                            : null),
                    "cad.sum_lengths_by_layer" => _provider.SumLengthsByLayer(
                        expectedDocId!,
                        hasParams && paramsEl.TryGetProperty("layer_filter", out var lf) && lf.ValueKind == JsonValueKind.String
                            ? lf.GetString()
                            : null),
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
