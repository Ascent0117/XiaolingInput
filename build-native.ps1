$ErrorActionPreference = 'Stop'
$hostRoot = Join-Path $PSScriptRoot 'host'
$frameworkRoot = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$wpfRoot = Join-Path $frameworkRoot 'WPF'
& (Join-Path $frameworkRoot 'csc.exe') /nologo /target:winexe /platform:x64 "/win32icon:$hostRoot\xiaoling.ico" "/win32manifest:$hostRoot\Settings.manifest" "/out:$hostRoot\Settings.exe" /reference:System.Net.Http.dll /reference:System.Web.Extensions.dll /reference:System.Xaml.dll "/reference:$wpfRoot\PresentationFramework.dll" "/reference:$wpfRoot\PresentationCore.dll" "/reference:$wpfRoot\WindowsBase.dll" "/reference:$wpfRoot\UIAutomationProvider.dll" "/reference:$wpfRoot\UIAutomationTypes.dll" "$hostRoot\NativeWindow.cs" "$hostRoot\Panels.cs" "$hostRoot\Controls.cs" "$hostRoot\Review.cs"
if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
