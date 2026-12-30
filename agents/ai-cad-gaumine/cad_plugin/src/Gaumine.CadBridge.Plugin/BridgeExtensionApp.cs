using System.Text;
using Autodesk.AutoCAD.Runtime;

[assembly: ExtensionApplication(typeof(Gaumine.CadBridge.Plugin.BridgeExtensionApp))]

namespace Gaumine.CadBridge.Plugin;

/// <summary>
/// AutoCAD .NET plugin entry point (read-only L0 V0).
/// Uses IdleUiThreadDispatcher (Application.Idle) so initialization succeeds
/// even when SynchronizationContext.Current is null during NETLOAD.
/// </summary>
public sealed class BridgeExtensionApp : IExtensionApplication
{
    private NamedPipeBridgeServer? _server;
    private IdleUiThreadDispatcher? _uiDispatcher;

    private static void LogInit(string message)
    {
        try
        {
            var dir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Gaumine");
            Directory.CreateDirectory(dir);
            var logPath = Path.Combine(dir, "bridge-init.log");
            File.AppendAllText(
                logPath,
                $"[{DateTime.UtcNow:O}] PID={Environment.ProcessId} {message}{Environment.NewLine}",
                new UTF8Encoding(false));
        }
        catch { /* ignore logging failure */ }
    }

    public void Initialize()
    {
        try
        {
            LogInit($"Initialize() V4 L1 started. SyncCtxNull={System.Threading.SynchronizationContext.Current is null}");
            _uiDispatcher = new IdleUiThreadDispatcher(Environment.CurrentManagedThreadId);
            var provider = new AutoCadReadProvider(_uiDispatcher);
            var writeProvider = new AutoCadWriteProvider(provider, _uiDispatcher);
            _server = new NamedPipeBridgeServer(provider, writeProvider);
            _server.Start();
            LogInit($"Initialize() V4 L1 OK. Pipe={_server.PipeName}");
            try
            {
                Autodesk.AutoCAD.ApplicationServices.Application.DocumentManager.MdiActiveDocument?
                    .Editor.WriteMessage($"\n[GAUMINE IPC V4 L1] Da nap thanh cong! Pipe: {_server.PipeName}\n");
            }
            catch { /* no active document yet */ }
        }
        catch (System.Exception ex)
        {
            LogInit($"Initialize() V3 FAILED: {ex}");
            try
            {
                Autodesk.AutoCAD.ApplicationServices.Application.DocumentManager.MdiActiveDocument?
                    .Editor.WriteMessage($"\n[GAUMINE IPC V3] LOI KHOI TAO: {ex.Message}\n");
            }
            catch { /* ignore editor failure */ }
        }
    }

    public void Terminate()
    {
        LogInit("Terminate() called.");
        _server?.Dispose();
        _server = null;
        _uiDispatcher?.Dispose();
        _uiDispatcher = null;
    }
}
