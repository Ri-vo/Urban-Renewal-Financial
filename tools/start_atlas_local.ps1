param(
    [string]$IndexDirectory = (Join-Path $PSScriptRoot '../tmp/atlas-local-coverage'),
    [string]$BuildingIndex,
    [ValidateRange(1, 65535)][int]$Port = 18675
)

$ErrorActionPreference = 'Stop'
$IndexDirectory = (Resolve-Path -LiteralPath $IndexDirectory).ProviderPath
foreach ($name in 'parcels-11.sqlite', 'parcels-41.sqlite') {
    $path = Join-Path $IndexDirectory $name
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Missing Atlas parcel index: $path. Set -IndexDirectory to the prepared AL_D002 indexes."
    }
}
if ($BuildingIndex) {
    $BuildingIndex = (Resolve-Path -LiteralPath $BuildingIndex).ProviderPath
}

$previousIndex = $env:ATLAS_PARCEL_INDEX
$previousExtract = $env:ATLAS_PARCEL_EXTRACT
$previousBuilding = $env:ATLAS_BUILDING_INDEX
$previousMode = $env:URF_SOURCE_GEO_MODE
Push-Location (Join-Path $PSScriptRoot '..')
try {
    # 서버 기본 모드는 postgres(#247)이므로, 준비된 필지 색인을 쓰는 로컬 실행은 file을 명시한다.
    $env:URF_SOURCE_GEO_MODE = 'file'
    $env:ATLAS_PARCEL_INDEX = $IndexDirectory
    $env:ATLAS_PARCEL_EXTRACT = $null
    if ($BuildingIndex) {
        $env:ATLAS_BUILDING_INDEX = $BuildingIndex
    }
    python -m services.review_ui.server --port $Port
    if ($LASTEXITCODE -ne 0) { throw "Atlas server exited with code $LASTEXITCODE" }
} finally {
    $env:ATLAS_PARCEL_INDEX = $previousIndex
    $env:ATLAS_PARCEL_EXTRACT = $previousExtract
    $env:ATLAS_BUILDING_INDEX = $previousBuilding
    $env:URF_SOURCE_GEO_MODE = $previousMode
    Pop-Location
}
