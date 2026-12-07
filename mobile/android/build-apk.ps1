param(
    [string]$SdkRoot = $(if ($env:ANDROID_SDK_ROOT) { $env:ANDROID_SDK_ROOT } else { $env:ANDROID_HOME }),
    [string]$JavaHome = $env:JAVA_HOME
)

$ErrorActionPreference = 'Stop'
if (-not $SdkRoot -or -not $JavaHome) {
    throw 'Set ANDROID_SDK_ROOT and JAVA_HOME, or pass -SdkRoot and -JavaHome.'
}
$env:JAVA_HOME = $JavaHome
$env:PATH = (Join-Path $JavaHome 'bin') + [IO.Path]::PathSeparator + $env:PATH

$androidJar = Join-Path $SdkRoot 'platforms/android-36/android.jar'
$tools = Join-Path $SdkRoot 'build-tools/36.0.0'
$javac = Join-Path $JavaHome 'bin/javac.exe'
$jar = Join-Path $JavaHome 'bin/jar.exe'
$keytool = Join-Path $JavaHome 'bin/keytool.exe'
$aapt = Join-Path $tools 'aapt2.exe'
$d8 = Join-Path $tools 'd8.bat'
$zipalign = Join-Path $tools 'zipalign.exe'
$apksigner = Join-Path $tools 'apksigner.bat'

foreach ($path in @($androidJar, $javac, $jar, $keytool, $aapt, $d8, $zipalign, $apksigner)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Missing build dependency $path"
    }
}

function Invoke-BuildTool($Path, [string[]]$Arguments) {
    & $Path @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Path exited with code $LASTEXITCODE." }
}

$build = Join-Path $PSScriptRoot 'build'
$work = Join-Path $build ('work-' + [guid]::NewGuid().ToString('N'))
$resources = Join-Path $work 'res'
$classes = Join-Path $work 'classes'
$dex = Join-Path $work 'dex'
$drawables = Join-Path $resources 'drawable-nodpi'
New-Item -ItemType Directory -Force -Path $classes, $dex, $drawables | Out-Null

try {
    Copy-Item -Recurse -LiteralPath (Join-Path $PSScriptRoot 'res/values') -Destination $resources
    $icon = Join-Path $PSScriptRoot '../../frontend/public/icons/sleep-sentinel-512.png'
    Copy-Item -LiteralPath $icon -Destination (Join-Path $drawables 'ic_launcher.png')
    $compiled = Join-Path $work 'compiled.zip'
    $unsigned = Join-Path $work 'unsigned.apk'
    $aligned = Join-Path $work 'aligned.apk'
    $output = Join-Path $build 'Smart-Sleep-Sentinel.apk'
    $tempOutput = Join-Path $work 'signed.apk'

    Invoke-BuildTool $aapt @('compile', '--dir', $resources, '-o', $compiled)
    Invoke-BuildTool $aapt @('link', '-I', $androidJar, '--manifest', (Join-Path $PSScriptRoot 'AndroidManifest.xml'),
        '--min-sdk-version', '26', '--target-sdk-version', '36', '-o', $unsigned, $compiled)
    $sourceFiles = @(Get-ChildItem -File -Recurse (Join-Path $PSScriptRoot 'src') -Filter '*.java' | ForEach-Object FullName)
    Invoke-BuildTool $javac (@('--release', '8', '-classpath', $androidJar, '-d', $classes) + $sourceFiles)
    $classJar = Join-Path $work 'classes.jar'
    Invoke-BuildTool $jar @('--create', '--file', $classJar, '-C', $classes, '.')
    Invoke-BuildTool $d8 @('--lib', $androidJar, '--min-api', '26', '--output', $dex, $classJar)
    Invoke-BuildTool $jar @('--update', '--file', $unsigned, '-C', $dex, 'classes.dex')
    Invoke-BuildTool $zipalign @('-f', '4', $unsigned, $aligned)

    $signingKey = Join-Path $build 'test-signing.p12'
    $passwordFile = Join-Path $build 'test-signing-password.txt'
    if (-not (Test-Path -LiteralPath $signingKey) -and -not (Test-Path -LiteralPath $passwordFile)) {
        $bytes = New-Object byte[] 24
        $random = [Security.Cryptography.RandomNumberGenerator]::Create()
        try { $random.GetBytes($bytes) } finally { $random.Dispose() }
        $env:SMART_SLEEP_ANDROID_KEY_PASSWORD = [Convert]::ToBase64String($bytes)
        Set-Content -LiteralPath $passwordFile -Encoding ascii -NoNewline -Value $env:SMART_SLEEP_ANDROID_KEY_PASSWORD
        Invoke-BuildTool $keytool @('-genkeypair', '-storetype', 'PKCS12', '-keystore', $signingKey,
            '-storepass:env', 'SMART_SLEEP_ANDROID_KEY_PASSWORD', '-alias', 'sleep-test', '-keyalg', 'RSA',
            '-keysize', '2048', '-validity', '10000', '-dname', 'CN=Smart Sleep Sentinel Test')
    } elseif ((Test-Path -LiteralPath $signingKey) -and (Test-Path -LiteralPath $passwordFile)) {
        $env:SMART_SLEEP_ANDROID_KEY_PASSWORD = Get-Content -LiteralPath $passwordFile -Raw
    } else {
        throw 'The local test-signing key and its password file must exist together.'
    }

    Invoke-BuildTool $apksigner @('sign', '--ks', $signingKey, '--ks-key-alias', 'sleep-test',
        '--ks-pass', 'env:SMART_SLEEP_ANDROID_KEY_PASSWORD', '--out', $tempOutput, $aligned)
    Invoke-BuildTool $apksigner @('verify', '--verbose', $tempOutput)
    Move-Item -LiteralPath $tempOutput -Destination $output -Force
    Invoke-BuildTool $aapt @('dump', 'badging', $output)
    Write-Output $output
} finally {
    Remove-Item Env:SMART_SLEEP_ANDROID_KEY_PASSWORD -ErrorAction SilentlyContinue
    $verifiedWork = (Resolve-Path -LiteralPath $work).Path
    $verifiedBuild = (Resolve-Path -LiteralPath $build).Path
    if ([IO.Path]::GetDirectoryName($verifiedWork) -eq $verifiedBuild -and (Split-Path -Leaf $verifiedWork) -match '^work-[a-f0-9]{32}$') {
        Remove-Item -LiteralPath $verifiedWork -Recurse -Force
    }
}
