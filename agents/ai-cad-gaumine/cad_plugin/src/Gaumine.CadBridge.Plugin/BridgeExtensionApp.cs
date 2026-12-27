using Autodesk.AutoCAD.Runtime;

[assembly: ExtensionApplication(typeof(Gaumine.CadBridge.Plugin.BridgeExtensionApp))]

namespace Gaumine.CadBridge.Plugin;

/// <summary>
/// AutoCAD .NET plugin entry point (read-only L0 V0).
/// Starts the user-scoped Named Pipe bridge server on Initialize and cleans it up on Terminate.
/// </summary>
public sealed class BridgeExtensionApp : IExtensionApplication
{
    private NamedPipeBridgeServer? _server;

    public void Initialize()
    {
        var provider = new AutoCadReadProvider(SynchronizationContext.Current);
        _server = new NamedPipeBridgeServer(provider);
        _server.Start();
    }

    public void Terminate()
    {
        _server?.Dispose();
        _server = null;
    }
}
