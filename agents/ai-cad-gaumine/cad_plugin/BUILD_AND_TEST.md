# Build & Test Guide — Gaumine.CadBridge (AutoCAD 2027.1 / .NET 10)

## 1. Prerequisites
- **Standalone Core & Unit Tests (Linux or Windows):** `.NET 10 SDK` (`dotnet --list-sdks`).
- **AutoCAD Plugin Build (`Gaumine.CadBridge.Plugin`):**
  - Windows 10/11 x64
  - `.NET 10 SDK`
  - **AutoCAD 2027.1 (`X.118.0.0`) Full** installed (or Autodesk AutoCAD 2027 .NET managed assemblies: `AcCoreMgd.dll`, `AcDbMgd.dll`, `AcMgd.dll`).
  - Pass install path via MSBuild property `-p:AutoCadDir="C:\Program Files\Autodesk\AutoCAD 2027"`.

## 2. Build & Test Pure Core (no AutoCAD DLLs needed)
```bash
dotnet test agents/ai-cad-gaumine/cad_plugin/tests/Gaumine.CadBridge.Core.Tests/Gaumine.CadBridge.Core.Tests.csproj
```

## 3. Build AutoCAD 2027 Plugin (Windows only — S01.05)
```powershell
dotnet build agents/ai-cad-gaumine/cad_plugin/src/Gaumine.CadBridge.Plugin/Gaumine.CadBridge.Plugin.csproj `
  -c Release -p:AutoCadDir="C:\Program Files\Autodesk\AutoCAD 2027"
```
Output DLLs (`Private=False` on Autodesk assemblies): `bin\Release\net10.0-windows\Gaumine.CadBridge.Plugin.dll`.

## 4. Rollback
- V0 does **not** replace the default COM backend.
- To disable or roll back: simply do not `NETLOAD` the plugin (or remove its `.bundle` folder after closing `acad.exe`) and keep using the existing Python COM backend.
