using Autodesk.AutoCAD.Runtime;

[assembly: ExtensionApplication(typeof(Gaumine.CadBridge.Plugin.BridgeExtensionApp))]

namespace Gaumine.CadBridge.Plugin;

/// <summary>
/// AutoCAD .NET plugin entry point (read-only L0 V0).
/// Captures the AutoCAD main UI SynchronizationContext and refuses to start
/// if unavailable (never falls back to running AutoCAD API off-thread).
/// </summary>
public sealed class BridgeExtensionApp : IExtensionApplication
{
    private NamedPipeBridgeServer? _server;

    public void Initialize()
    {
        var uiDispatcher = new SyncContextUiDispatcher(
            System.Threading.SynchronizationContext.Current,
            Environment.CurrentManagedThreadId);
        var provider = new AutoCadReadProvider(uiDispatcher);
        _server = new NamedPipeBridgeServer(provider);
        _server.Start();
        try
        {
            Autodesk.AutoCAD.ApplicationServices.Application.DocumentManager.MdiActiveDocument?
                .Editor.WriteMessage($"\n[GAUMINE IPC V2] Da nap thanh cong! Pipe: {_server.PipeName}\n");
        }
        catch { /* no active document yet */ }
    }

    public void Terminate()
    {
        _server?.Dispose();
        _server = null;
    }
}
