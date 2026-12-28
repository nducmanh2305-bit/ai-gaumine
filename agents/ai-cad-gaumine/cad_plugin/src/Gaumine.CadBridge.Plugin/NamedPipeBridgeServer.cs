using System.IO.Pipes;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;
using System.Text.Json;
using Gaumine.CadBridge.Core;

namespace Gaumine.CadBridge.Plugin;

/// <summary>
/// Local Windows Named Pipe JSON-RPC 2.0 server restricted strictly to the current user SID.
/// </summary>
public sealed class NamedPipeBridgeServer : IDisposable
{
    private readonly BridgeDispatcher _dispatcher;
    private readonly ICadReadProvider _provider;
    private readonly string _pipeName;
    private readonly string _discoveryPath;
    private readonly CancellationTokenSource _cts = new();
    private Task? _listenTask;

    public NamedPipeBridgeServer(ICadReadProvider provider)
    {
        _provider = provider;
        _dispatcher = new BridgeDispatcher(provider);
        _pipeName = $"gaumine-cad-v1-{provider.ProcessId}-{provider.SessionId[..8]}";
        var dir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Gaumine");
        Directory.CreateDirectory(dir);
        _discoveryPath = Path.Combine(dir, $"bridge-session-{provider.ProcessId}.json");
    }

    public void Start()
    {
        WriteDiscoveryFile();
        _listenTask = Task.Run(() => AcceptLoopAsync(_cts.Token));
    }

    private void WriteDiscoveryFile()
    {
        var payload = new
        {
            pipe_name = $@"\\.\pipe\{_pipeName}",
            session_id = _provider.SessionId,
            process_id = _provider.ProcessId,
            acad_version = _provider.AcadVersion,
            protocol_version = BridgeConstants.ProtocolVersion,
            read_only = true,
        };
        File.WriteAllText(_discoveryPath, JsonSerializer.Serialize(payload), new UTF8Encoding(false));
    }

    private async Task AcceptLoopAsync(CancellationToken ct)
    {
        var currentUser = WindowsIdentity.GetCurrent().User!;
        while (!ct.IsCancellationRequested)
        {
            var security = new PipeSecurity();
            security.AddAccessRule(new PipeAccessRule(
                currentUser,
                PipeAccessRights.FullControl,
                AccessControlType.Allow));

            await using var server = NamedPipeServerStreamAcl.Create(
                _pipeName,
                PipeDirection.InOut,
                1,
                PipeTransmissionMode.Byte,
                PipeOptions.Asynchronous | PipeOptions.CurrentUserOnly,
                0,
                0,
                security);

            try
            {
                await server.WaitForConnectionAsync(ct).ConfigureAwait(false);
                using var reader = new StreamReader(server, Encoding.UTF8, false, 4096, leaveOpen: true);
                await using var writer = new StreamWriter(server, new UTF8Encoding(false), 4096, leaveOpen: true)
                {
                    AutoFlush = true,
                };

                while (server.IsConnected && !ct.IsCancellationRequested)
                {
                    var line = await reader.ReadLineAsync(ct).ConfigureAwait(false);
                    if (line is null) break;
                    var response = _dispatcher.HandleLine(line);
                    await writer.WriteLineAsync(response).ConfigureAwait(false);
                }
            }
            catch (OperationCanceledException)
            {
                break;
            }
            catch (IOException)
            {
                // Client disconnected; accept next connection cleanly.
            }
        }
    }

    public void Dispose()
    {
        _cts.Cancel();
        try { _listenTask?.Wait(TimeSpan.FromSeconds(1)); } catch { /* ignore shutdown timeout */ }
        try { if (File.Exists(_discoveryPath)) File.Delete(_discoveryPath); } catch { /* ignore cleanup */ }
        _cts.Dispose();
    }
}
