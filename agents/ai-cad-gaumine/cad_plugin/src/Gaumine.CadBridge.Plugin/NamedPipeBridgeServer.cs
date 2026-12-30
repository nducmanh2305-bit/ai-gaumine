using System.IO.Pipes;
using System.Text;
using System.Text.Json;
using Gaumine.CadBridge.Core;

namespace Gaumine.CadBridge.Plugin;

/// <summary>
/// Local Windows Named Pipe JSON-RPC 2.0 server restricted strictly to the current user
/// via PipeOptions.CurrentUserOnly. Logs fatal startup/loop errors to %LOCALAPPDATA%\Gaumine\.
/// </summary>
public sealed class NamedPipeBridgeServer : IDisposable
{
    private readonly BridgeDispatcher _dispatcher;
    private readonly ICadReadProvider _provider;
    private readonly string _pipeName;
    private readonly string _discoveryPath;
    private readonly string _logPath;
    private readonly CancellationTokenSource _cts = new();
    private readonly ManualResetEventSlim _firstPipeReady = new(false);
    private Task? _listenTask;

    public NamedPipeBridgeServer(ICadReadProvider provider, ICadWriteProvider? writeProvider = null)
    {
        _provider = provider;
        _dispatcher = new BridgeDispatcher(provider, writeProvider);
        _pipeName = $"gaumine-cad-v1-{provider.ProcessId}-{provider.SessionId[..8]}";
        var dir = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Gaumine");
        Directory.CreateDirectory(dir);
        _discoveryPath = Path.Combine(dir, $"bridge-session-{provider.ProcessId}.json");
        _logPath = Path.Combine(dir, $"bridge-error-{provider.ProcessId}.log");
    }

    public void Start()
    {
        _listenTask = Task.Run(() => AcceptLoopAsync(_cts.Token));
        // Only publish discovery file once the first Named Pipe instance is created
        if (_firstPipeReady.Wait(TimeSpan.FromSeconds(2)))
        {
            WriteDiscoveryFile();
        }
        else
        {
            LogError("Timed out waiting for NamedPipeServerStream creation.");
        }
    }

    public string PipeName => $@"\\.\pipe\{_pipeName}";

    private void WriteDiscoveryFile()
    {
        var payload = new
        {
            pipe_name = PipeName,
            session_id = _provider.SessionId,
            process_id = _provider.ProcessId,
            acad_version = _provider.AcadVersion,
            protocol_version = BridgeConstants.ProtocolVersion,
            build_tag = "v3",
            read_only = true,
        };
        File.WriteAllText(_discoveryPath, JsonSerializer.Serialize(payload), new UTF8Encoding(false));
    }

    private void LogError(string message)
    {
        try
        {
            File.AppendAllText(
                _logPath,
                $"[{DateTime.UtcNow:O}] {message}{Environment.NewLine}",
                new UTF8Encoding(false));
        }
        catch
        {
            // never throw from error logger
        }
    }

    private async Task AcceptLoopAsync(CancellationToken ct)
    {
        LogError($"AcceptLoop started for pipe '{_pipeName}'");
        while (!ct.IsCancellationRequested)
        {
            NamedPipeServerStream? server = null;
            try
            {
                server = new NamedPipeServerStream(
                    _pipeName,
                    PipeDirection.InOut,
                    1,
                    PipeTransmissionMode.Byte,
                    PipeOptions.Asynchronous | PipeOptions.CurrentUserOnly);

                LogError("NamedPipeServerStream created.");
                _firstPipeReady.Set();

                await server.WaitForConnectionAsync(ct).ConfigureAwait(false);
                LogError("Client connected.");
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
                LogError("Client disconnected cleanly.");
            }
            catch (OperationCanceledException)
            {
                LogError("AcceptLoop cancelled.");
                break;
            }
            catch (IOException ex)
            {
                LogError($"AcceptLoop IOException: {ex.Message}");
                await Task.Delay(200, ct).ConfigureAwait(false);
            }
            catch (Exception ex)
            {
                LogError($"AcceptLoop exception: {ex}");
                _firstPipeReady.Set();
                break;
            }
            finally
            {
                if (server is not null)
                {
                    await server.DisposeAsync().ConfigureAwait(false);
                }
            }
        }
        LogError("AcceptLoop exited.");
    }

    public void Dispose()
    {
        LogError("Dispose called.");
        _cts.Cancel();
        try { _listenTask?.Wait(TimeSpan.FromSeconds(1)); } catch { /* ignore shutdown timeout */ }
        try { if (File.Exists(_discoveryPath)) File.Delete(_discoveryPath); } catch { /* ignore cleanup */ }
        _firstPipeReady.Dispose();
        _cts.Dispose();
    }
}
