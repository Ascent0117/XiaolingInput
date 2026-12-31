param([Parameter(Mandatory=$true)][string]$Installer)
$ErrorActionPreference='Stop'
$file=Get-Item -LiteralPath $Installer
if($file.Name -notmatch '^Xiaoling-([0-9]+(?:\.[0-9]+){1,3})-Setup-x64\.exe$'){
    throw 'Unexpected installer name. Use Xiaoling-VERSION-Setup-x64.exe.'
}
$version=$Matches[1]
if($file.VersionInfo.ProductVersion.Trim() -ne $version){
    throw 'Windows product version differs from the installer name.'
}
$releaseLimit=2GB
$headroom=$releaseLimit - 1 - $file.Length
if($headroom -lt 0){throw 'GitHub Releases requires each file to be smaller than 2 GiB.'}
Write-Output ('Installer {0:N1} MiB, remaining capacity {1:N1} MiB' -f ($file.Length/1MB),($headroom/1MB))
if($headroom -lt 200MB){Write-Warning 'Less than 200 MiB remains before the GitHub asset limit.'}
$checksum=(Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
($checksum+'  '+$file.Name) | Set-Content -LiteralPath (Join-Path $file.DirectoryName 'SHA256SUMS.txt') -Encoding ascii
