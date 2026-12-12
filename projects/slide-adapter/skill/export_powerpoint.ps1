param([string]$InputPath, [string]$OutputPath)
$ErrorActionPreference = 'Stop'
$powerpoint = New-Object -ComObject PowerPoint.Application
$deck = $null
try {
    $deck = $powerpoint.Presentations.Open($InputPath, -1, 0, 0)
    $deck.SaveAs($OutputPath, 32)
}
finally {
    if ($null -ne $deck) {
        $deck.Close()
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($deck)
    }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($powerpoint)
}
