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

        private void CheckDoc(string expected)
        {
            if (string.IsNullOrWhiteSpace(expected) || expected != ActiveDocId)
                throw new CadBridgeException(BridgeConstants.ErrDocMismatch, "DOC_MISMATCH", "Doc changed");
        }

        public PingResult Ping() => new(SessionId, ActiveDocId, ProcessId, AcadVersion, true);

        public DrawingStateResult GetDrawingState(string expectedDocumentId)
        {
            CheckDoc(expectedDocumentId);
            var u = InsunitsHelper.Resolve(Insunits);
            return new DrawingStateResult(SessionId, ActiveDocId, "TEST.dwg", "0",
                u.Insunits, u.UnitName, u.UnitStatus,
                new[] { new LayerDto("0", 7, true, false) },
                new[] { "AC_UNIT" }, 10, 0);
        }

        public BlockCountResult CountBlocks(string expectedDocumentId, string? blockNameFilter)
        {
            CheckDoc(expectedDocumentId);
            var u = InsunitsHelper.Resolve(Insunits);
            return new BlockCountResult(SessionId, ActiveDocId, u.Insunits, u.UnitName, u.UnitStatus,
                new[] { new BlockCountDto("AC_UNIT", 3) });
        }

        public LengthSummaryResult SumLengthsByLayer(string expectedDocumentId, string? layerFilter)
        {
            CheckDoc(expectedDocumentId);
            var u = InsunitsHelper.Resolve(Insunits);
            return new LengthSummaryResult(SessionId, ActiveDocId, u.Insunits, u.UnitName, u.UnitStatus,
                new[] { new LengthSummaryDto("ME-AC-PIPE-GAS", 2, 120.5) });
        }

        public OpenDocumentsResult ListOpenDocuments() =>
            new(SessionId, ActiveDocId, new[] { "TEST.dwg", "PLAN_2.dwg" });

        public PickPointResult PickPoint(string expectedDocumentId, string prompt, (double X, double Y)? basePoint)
        {
            CheckDoc(expectedDocumentId);
            return new PickPointResult(SessionId, ActiveDocId, false, new[] { 123.5, 456.0 });
        }

        public PickPolylineResult PickPolylinePoints(string expectedDocumentId, string prompt, (double X, double Y) startPoint)
        {
            CheckDoc(expectedDocumentId);
            return new PickPolylineResult(
                SessionId,
                ActiveDocId,
                false,
                new[] { new[] { startPoint.X + 100.0, startPoint.Y }, new[] { startPoint.X + 100.0, startPoint.Y + 200.0 } });
        }

        public QaIssuesResult InspectQaIssues(string expectedDocumentId)
        {
            CheckDoc(expectedDocumentId);
            return new QaIssuesResult(
                SessionId,
                ActiveDocId,
                DimOverrideCount: 2,
                DimOverrideSamples: new[] { "A-DIM: '3000'", "A-DIM: '1200'" },
                NonBylayerCount: 1,
                NonBylayerSamples: new[] { "Line@A-WALL (ACI 1)" },
                DuplicateBlockCount: 1,
                DuplicateBlockSamples: new[] { "AC_UNIT @ (100.0, 200.0) x2" });
        }
    }

    private sealed class GuardedUiDispatcher : IUiThreadDispatcher
    {
        public bool IsAvailable { get; set; } = true;
        public bool SimulateExpired { get; set; } = false;
        public int InvokedCount { get; private set; }

        public T Invoke<T>(Func<T> action, TimeSpan timeout)
        {
            if (!IsAvailable)
                throw new CadBridgeException(BridgeConstants.ErrUiThreadUnavailable, "UI_THREAD_UNAVAILABLE", "No UI context");
            if (SimulateExpired)
                throw new CadBridgeException(BridgeConstants.ErrRequestExpired, "REQUEST_EXPIRED", "Expired before UI start");
            InvokedCount++;
            return action();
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
        var json = "{\"jsonrpc\":\"2.0\",\"id\":\"9\",\"protocol_version\":\"1.0\",\"session_id\":\"sess-abc\",\"document_id\":\"doc-1\",\"method\":\"" + method + "\",\"params\":{}}";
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
    public void MissingRequestIdSessionIdOrDocumentIdRejected()
    {
        var d = new BridgeDispatcher(new FakeReadProvider());

        var noId = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"","protocol_version":"1.0","method":"cad.ping","params":{}}"""));
        Assert.Equal("ID_MISSING", noId.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());

        var noSess = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"10","protocol_version":"1.0","session_id":"","document_id":"doc-1","method":"cad.count_blocks","params":{}}"""));
        Assert.Equal("SESSION_MISMATCH", noSess.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());

        var noDoc = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"11","protocol_version":"1.0","session_id":"sess-abc","method":"cad.count_blocks","params":{}}"""));
        Assert.Equal("DOC_ID_MISSING", noDoc.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());
    }

    [Fact]
    public void UiDispatcherBlocksMissingContextAndExpiredRequests()
    {
        var ui = new GuardedUiDispatcher { IsAvailable = false };
        var called = false;
        var ex1 = Assert.Throws<CadBridgeException>(() => ui.Invoke(() => { called = true; return 1; }, TimeSpan.FromSeconds(1)));
        Assert.Equal("UI_THREAD_UNAVAILABLE", ex1.Code);
        Assert.False(called);

        ui.IsAvailable = true;
        ui.SimulateExpired = true;
        var ex2 = Assert.Throws<CadBridgeException>(() => ui.Invoke(() => { called = true; return 1; }, TimeSpan.FromMilliseconds(50)));
        Assert.Equal("REQUEST_EXPIRED", ex2.Code);
        Assert.False(called);
        Assert.Equal(0, ui.InvokedCount);
    }

    [Fact]
    public void UnitsPreserveMmInchAndUnknown()
    {
        Assert.Equal(1.0, InsunitsHelper.Resolve(4).FactorToMm);
        Assert.Equal(25.4, InsunitsHelper.Resolve(1).FactorToMm);
        Assert.Equal("UNKNOWN", InsunitsHelper.Resolve(0).UnitStatus);
        Assert.Equal("UNKNOWN", InsunitsHelper.Resolve(99).UnitStatus);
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

    [Fact]
    public void ListOpenDocumentsAndPickMethodsSucceed()
    {
        var d = new BridgeDispatcher(new FakeReadProvider());

        // list_open_documents requires session_id but NOT document_id
        var docs = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"20","protocol_version":"1.0","session_id":"sess-abc","method":"cad.list_open_documents","params":{}}"""));
        var docArr = docs.RootElement.GetProperty("result").GetProperty("documents");
        Assert.Equal(2, docArr.GetArrayLength());
        Assert.Equal("TEST.dwg", docArr[0].GetString());

        // pick_point requires document_id
        var missingDoc = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"21","protocol_version":"1.0","session_id":"sess-abc","method":"cad.pick_point","params":{"prompt":"Pick"}}"""));
        Assert.Equal("DOC_ID_MISSING", missingDoc.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());

        var pt = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"22","protocol_version":"1.0","session_id":"sess-abc","document_id":"doc-1","method":"cad.pick_point","params":{"prompt":"Pick","base_point":[10,20]}}"""));
        Assert.False(pt.RootElement.GetProperty("result").GetProperty("cancelled").GetBoolean());
        Assert.Equal(123.5, pt.RootElement.GetProperty("result").GetProperty("point")[0].GetDouble());

        var poly = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"23","protocol_version":"1.0","session_id":"sess-abc","document_id":"doc-1","method":"cad.pick_polyline_points","params":{"prompt":"Next","start_point":[10,20]}}"""));
        var pts = poly.RootElement.GetProperty("result").GetProperty("points");
        Assert.Equal(2, pts.GetArrayLength());
        Assert.Equal(110.0, pts[0][0].GetDouble());
    }

    [Fact]
    public void InspectQaIssuesDispatchesAndEnforcesDocId()
    {
        var d = new BridgeDispatcher(new FakeReadProvider());

        var missingDoc = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"30","protocol_version":"1.0","session_id":"sess-abc","method":"cad.inspect_qa_issues","params":{}}"""));
        Assert.Equal("DOC_ID_MISSING", missingDoc.RootElement.GetProperty("error").GetProperty("data").GetProperty("code").GetString());

        var qa = JsonDocument.Parse(d.HandleLine(
            """{"jsonrpc":"2.0","id":"31","protocol_version":"1.0","session_id":"sess-abc","document_id":"doc-1","method":"cad.inspect_qa_issues","params":{}}"""));
        var res = qa.RootElement.GetProperty("result");
        Assert.Equal("doc-1", res.GetProperty("document_id").GetString());
        Assert.Equal(2, res.GetProperty("dim_override_count").GetInt32());
        Assert.Equal("A-DIM: '3000'", res.GetProperty("dim_override_samples")[0].GetString());
        Assert.Equal(1, res.GetProperty("non_bylayer_count").GetInt32());
        Assert.Equal("Line@A-WALL (ACI 1)", res.GetProperty("non_bylayer_samples")[0].GetString());
        Assert.Equal(1, res.GetProperty("duplicate_block_count").GetInt32());
        Assert.Equal("AC_UNIT @ (100.0, 200.0) x2", res.GetProperty("duplicate_block_samples")[0].GetString());
    }
}
