using System.Text.Json;
using Gaumine.CadBridge.Core;
using Xunit;

namespace Gaumine.CadBridge.Core.Tests;

public sealed class BridgeDispatcherTests
{
    private sealed class FakeReadProvider : ICadReadProvider
    {
        public string SessionId { get; set; } = "sess-abc";
        public int ProcessId => 9999;
        public string AcadVersion => "2027.1 (X.118.0.0)";
        public string ActiveDocId { get; set; } = "doc-1";
        public int Insunits { get; set; } = 4;

        private void CheckDoc(string? expected)
        {
            if (!string.IsNullOrEmpty(expected) && expected != ActiveDocId)
                throw new CadBridgeException(BridgeConstants.ErrDocMismatch, "DOC_MISMATCH", "Doc changed");
        }

        public PingResult Ping() => new(SessionId, ActiveDocId, ProcessId, AcadVersion, true);

        public DrawingStateResult GetDrawingState(string? expectedDocumentId)
        {
            CheckDoc(expectedDocumentId);
            var u = InsunitsHelper.Resolve(Insunits);
            return new DrawingStateResult(SessionId, ActiveDocId, "TEST.dwg", "0",
                u.Insunits, u.UnitName, u.UnitStatus,
                new[] { new LayerDto("0", 7, true, false) },
                new[] { "AC_UNIT" }, 10, 0);
        }

        public BlockCountResult CountBlocks(string? expectedDocumentId, string? blockNameFilter)
        {
            CheckDoc(expectedDocumentId);
            var u = InsunitsHelper.Resolve(Insunits);
            return new BlockCountResult(SessionId, ActiveDocId, u.Insunits, u.UnitName, u.UnitStatus,
                new[] { new BlockCountDto("AC_UNIT", 3) });
        }

        public LengthSummaryResult SumLengthsByLayer(string? expectedDocumentId, string? layerFilter)
        {
            CheckDoc(expectedDocumentId);
            var u = InsunitsHelper.Resolve(Insunits);
            return new LengthSummaryResult(SessionId, ActiveDocId, u.Insunits, u.UnitName, u.UnitStatus,
                new[] { new LengthSummaryDto("ME-AC-PIPE-GAS", 2, 120.5) });
        }
    }

    [Fact]
    public void PingAndReadMethodsSucceed()
    {
        var d = new BridgeDispatcher(new FakeReadProvider());
        var ping = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"1","protocol_version":"1.0","method":"cad.ping","params":{}}"""));
        Assert.True(ping.RootElement.GetProperty("result").GetProperty("read_only").GetBoolean());

        var blocks = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"2","protocol_version":"1.0","session_id":"sess-abc","document_id":"doc-1","method":"cad.count_blocks","params":{}}"""));
        Assert.Equal(3, blocks.RootElement.GetProperty("result").GetProperty("blocks")[0].GetProperty("count").GetInt32());
    }

    [Theory]
    [InlineData("cad.add_line")]
    [InlineData("cad.send_command")]
    [InlineData("cad.set_selection_layer")]
    public void DisallowedMethodsReturnReadOnlyV0(string method)
    {
        var d = new BridgeDispatcher(new FakeReadProvider());
        var json = "{\"jsonrpc\":\"2.0\",\"id\":\"9\",\"protocol_version\":\"1.0\",\"session_id\":\"sess-abc\",\"method\":\"" + method + "\",\"params\":{}}";
        var resp = JsonDocument.Parse(d.HandleLine(json));
        Assert.Equal("READ_ONLY_V0", resp.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());
    }

    [Fact]
    public void SessionMismatchAndDocMismatchRejected()
    {
        var provider = new FakeReadProvider();
        var d = new BridgeDispatcher(provider);

        var badSess = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"3","protocol_version":"1.0","session_id":"wrong","document_id":"doc-1","method":"cad.count_blocks","params":{}}"""));
        Assert.Equal("SESSION_MISMATCH", badSess.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());

        provider.ActiveDocId = "doc-reopened";
        var badDoc = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"4","protocol_version":"1.0","session_id":"sess-abc","document_id":"doc-1","method":"cad.count_blocks","params":{}}"""));
        Assert.Equal("DOC_MISMATCH", badDoc.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());
    }

    [Fact]
    public void UnitsPreserveMmInchAndUnknown()
    {
        Assert.Equal(1.0, InsunitsHelper.Resolve(4).FactorToMm);
        Assert.Equal(25.4, InsunitsHelper.Resolve(1).FactorToMm);
        Assert.Equal("UNKNOWN", InsunitsHelper.Resolve(0).UnitStatus);
        Assert.Null(InsunitsHelper.Resolve(0).FactorToMm);
    }

    [Fact]
    public void MalformedJsonAndProtocolMismatchRejected()
    {
        var d = new BridgeDispatcher(new FakeReadProvider());
        var badJson = JsonDocument.Parse(d.HandleLine("{oops"));
        Assert.Equal("MALFORMED_JSON", badJson.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());

        var badVer = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"5","protocol_version":"2.0","method":"cad.ping","params":{}}"""));
        Assert.Equal("PROTOCOL_MISMATCH", badVer.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());
    }
}
