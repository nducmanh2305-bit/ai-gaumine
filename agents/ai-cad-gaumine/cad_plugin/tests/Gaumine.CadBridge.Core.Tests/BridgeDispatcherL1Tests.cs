using System.Text.Json;
using Gaumine.CadBridge.Core;
using Xunit;

namespace Gaumine.CadBridge.Core.Tests;

public sealed class BridgeDispatcherL1Tests
{
    private sealed class FakeReadProvider : ICadReadProvider
    {
        public string SessionId => "sess-l1";
        public int ProcessId => 42;
        public string AcadVersion => "26.0s";

        public PingResult Ping() => new(SessionId, "doc-1", ProcessId, AcadVersion, true);
        public DrawingStateResult GetDrawingState(string expectedDocumentId) => throw new NotImplementedException();
        public BlockCountResult CountBlocks(string expectedDocumentId, string? blockNameFilter) => throw new NotImplementedException();
        public LengthSummaryResult SumLengthsByLayer(string expectedDocumentId, string? layerFilter) => throw new NotImplementedException();
        public OpenDocumentsResult ListOpenDocuments() => throw new NotImplementedException();
        public PickPointResult PickPoint(string expectedDocumentId, string prompt, (double X, double Y)? basePoint) => throw new NotImplementedException();
        public PickPolylineResult PickPolylinePoints(string expectedDocumentId, string prompt, (double X, double Y) startPoint) => throw new NotImplementedException();
        public QaIssuesResult InspectQaIssues(string expectedDocumentId) => throw new NotImplementedException();
    }

    private sealed class FakeWriteProvider : ICadWriteProvider
    {
        public string? LastMethod { get; private set; }
        public string? LastDocId { get; private set; }

        public WriteActionResult EnsureLayer(string expectedDocumentId, string name, int colorIndex, bool setActive)
        {
            LastMethod = $"ensure_layer:{name}:{colorIndex}:{setActive}";
            LastDocId = expectedDocumentId;
            return new WriteActionResult("sess-l1", expectedDocumentId, true, "ok", "1A");
        }

        public WriteActionResult AddLine(string expectedDocumentId, double x1, double y1, double x2, double y2, string? layer)
        {
            LastMethod = $"add_line:{x1},{y1}->{x2},{y2}:{layer}";
            LastDocId = expectedDocumentId;
            return new WriteActionResult("sess-l1", expectedDocumentId, true, "ok", "1B");
        }

        public WriteActionResult AddPolyline(
            string expectedDocumentId,
            IReadOnlyList<(double X, double Y)> points,
            bool closed,
            double constantWidth,
            string? layer)
        {
            LastMethod = $"add_polyline:{points.Count}:{closed}:{constantWidth}:{layer}";
            LastDocId = expectedDocumentId;
            return new WriteActionResult("sess-l1", expectedDocumentId, true, "ok", "1C");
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
            LastMethod = $"add_text:{text}:{height}:{rotationDeg}:{layer}";
            LastDocId = expectedDocumentId;
            return new WriteActionResult("sess-l1", expectedDocumentId, true, "ok", "1D");
        }

        public WriteActionResult BeginUndoGroup(string expectedDocumentId, string? label)
        {
            LastMethod = $"begin_undo_group:{label ?? "AI_GAUMINE"}";
            LastDocId = expectedDocumentId;
            return new WriteActionResult("sess-l1", expectedDocumentId, true, "ok", null);
        }

        public WriteActionResult EndUndoGroup(string expectedDocumentId)
        {
            LastMethod = "end_undo_group";
            LastDocId = expectedDocumentId;
            return new WriteActionResult("sess-l1", expectedDocumentId, true, "ok", null);
        }
    }

    [Fact]
    public void Ping_Reports_L1_When_WriteProvider_Is_Present()
    {
        var disp = new BridgeDispatcher(new FakeReadProvider(), new FakeWriteProvider());
        var req = JsonSerializer.Serialize(new
        {
            jsonrpc = "2.0",
            id = "r1",
            protocol_version = "1.0",
            method = "cad.ping",
            @params = new { },
        });
        using var doc = JsonDocument.Parse(disp.HandleLine(req));
        var result = doc.RootElement.GetProperty("result");
        Assert.False(result.GetProperty("read_only").GetBoolean());
        Assert.Equal("L1", result.GetProperty("bridge_level").GetString());
    }

    [Fact]
    public void All_Four_L1_Write_Commands_Succeed_With_Matching_Ids()
    {
        var writer = new FakeWriteProvider();
        var disp = new BridgeDispatcher(new FakeReadProvider(), writer);

        var layerResp = disp.HandleLine(JsonSerializer.Serialize(new
        {
            jsonrpc = "2.0",
            id = "w1",
            protocol_version = "1.0",
            session_id = "sess-l1",
            document_id = "doc-1",
            method = "cad.ensure_layer",
            @params = new { name = "ME-AC-PIPE-GAS", color_index = 1, set_active = true },
        }));
        Assert.Contains("\"ok\":true", layerResp);
        Assert.Equal("ensure_layer:ME-AC-PIPE-GAS:1:True", writer.LastMethod);

        var lineResp = disp.HandleLine(JsonSerializer.Serialize(new
        {
            jsonrpc = "2.0",
            id = "w2",
            protocol_version = "1.0",
            session_id = "sess-l1",
            document_id = "doc-1",
            method = "cad.add_line",
            @params = new { start = new[] { 0.0, 0.0 }, end = new[] { 100.0, 50.0 }, layer = "0" },
        }));
        Assert.Contains("\"handle\":\"1B\"", lineResp);

        var plResp = disp.HandleLine(JsonSerializer.Serialize(new
        {
            jsonrpc = "2.0",
            id = "w3",
            protocol_version = "1.0",
            session_id = "sess-l1",
            document_id = "doc-1",
            method = "cad.add_polyline",
            @params = new
            {
                points = new[] { new[] { 0.0, 0.0 }, new[] { 500.0, 0.0 }, new[] { 500.0, 300.0 } },
                closed = false,
                constant_width = 25.0,
                layer = "ME-AC-PIPE-GAS",
            },
        }));
        Assert.Contains("\"handle\":\"1C\"", plResp);
        Assert.Equal("add_polyline:3:False:25:ME-AC-PIPE-GAS", writer.LastMethod);

        var txtResp = disp.HandleLine(JsonSerializer.Serialize(new
        {
            jsonrpc = "2.0",
            id = "w4",
            protocol_version = "1.0",
            session_id = "sess-l1",
            document_id = "doc-1",
            method = "cad.add_text",
            @params = new { text = "AC01", position = new[] { 10.0, 20.0 }, height = 180.0, rotation_deg = 90.0 },
        }));
        Assert.Contains("\"handle\":\"1D\"", txtResp);
        Assert.Equal("add_text:AC01:180:90:", writer.LastMethod);
    }

    [Fact]
    public void Invalid_Params_And_Raw_Commands_Are_Rejected()
    {
        var disp = new BridgeDispatcher(new FakeReadProvider(), new FakeWriteProvider());

        var badPl = disp.HandleLine(JsonSerializer.Serialize(new
        {
            jsonrpc = "2.0",
            id = "e1",
            protocol_version = "1.0",
            session_id = "sess-l1",
            document_id = "doc-1",
            method = "cad.add_polyline",
            @params = new { points = new[] { new[] { 0.0, 0.0 } } },
        }));
        Assert.Contains("INVALID_PARAMS", badPl);

        var rawCmd = disp.HandleLine(JsonSerializer.Serialize(new
        {
            jsonrpc = "2.0",
            id = "e2",
            protocol_version = "1.0",
            session_id = "sess-l1",
            document_id = "doc-1",
            method = "cad.send_command",
            @params = new { command = "ERASE ALL" },
        }));
        Assert.Contains("READ_ONLY_V0", rawCmd);
    }

    [Fact]
    public void L1_UndoGroup_Dispatches_To_WriteProvider()
    {
        var write = new FakeWriteProvider();
        var disp = new BridgeDispatcher(new FakeReadProvider(), write);

        var begin = disp.HandleLine(JsonSerializer.Serialize(new
        {
            jsonrpc = "2.0",
            id = "u1",
            protocol_version = "1.0",
            session_id = "sess-l1",
            document_id = "doc-1",
            method = "cad.begin_undo_group",
            @params = new { label = "HVAC_BATCH" },
        }));
        Assert.DoesNotContain("\"error\"", begin);
        Assert.Equal("begin_undo_group:HVAC_BATCH", write.LastMethod);

        var end = disp.HandleLine(JsonSerializer.Serialize(new
        {
            jsonrpc = "2.0",
            id = "u2",
            protocol_version = "1.0",
            session_id = "sess-l1",
            document_id = "doc-1",
            method = "cad.end_undo_group",
        }));
        Assert.DoesNotContain("\"error\"", end);
        Assert.Equal("end_undo_group", write.LastMethod);
    }
}
