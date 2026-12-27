# Build & Test Guide — Gaumine.CadBridge (AutoCAD 2027.1 / .NET 10)

## 1. Prerequisites
- **Standalone Core & Unit Tests (Linux or Windows):** `.NET 10 SDK` (`dotnet --list-sdks`).
- **AutoCAD Plugin Build (`Gaumine.CadBridge.Plugin`):**
  - Windows 10/11 x64
  - `.NET 10 SDK`
  - **AutoCAD 2027.1 (`X.118.0.0`) Full** installed (providing `AcCoreMgd.dll`, `AcDbMgd.dll`, `AcMgd.dll`).
  - Pass the AutoCAD directory via `-p:AutoCadDir="C:\Program Files\Autodesk\AutoCAD 2027"`.
  - **Do NOT commit Autodesk DLLs, `bin/`, or `obj/` to Git.** (`cad_plugin/.gitignore` excludes `bin/` and `obj/`.)

## 2. Restore & Test Pure Core (no AutoCAD DLLs needed)
```bash
dotnet restore agents/ai-cad-gaumine/cad_plugin/tests/Gaumine.CadBridge.Core.Tests/Gaumine.CadBridge.Core.Tests.csproj
dotnet test agents/ai-cad-gaumine/cad_plugin/tests/Gaumine.CadBridge.Core.Tests/Gaumine.CadBridge.Core.Tests.csproj --no-restore
```

## 3. Restore & Build AutoCAD 2027 Plugin (Windows only — S01.05)
```powershell
dotnet restore agents/ai-cad-gaumine/cad_plugin/src/Gaumine.CadBridge.Plugin/Gaumine.CadBridge.Plugin.csproj `
  -p:AutoCadDir="C:\Program Files\Autodesk\AutoCAD 2027"
dotnet build agents/ai-cad-gaumine/cad_plugin/src/Gaumine.CadBridge.Plugin/Gaumine.CadBridge.Plugin.csproj `
  -c Release --no-restore -p:AutoCadDir="C:\Program Files\Autodesk\AutoCAD 2027"
```
Output DLL (`Private=False` on Autodesk assemblies): `bin\Release\net10.0-windows\Gaumine.CadBridge.Plugin.dll`.

## 4. Rollback
- V0 does **not** replace the default COM backend.
- To disable or roll back: do not `NETLOAD` the plugin (or remove its `.bundle` folder after closing `acad.exe`) and keep using the existing Python COM backend.
