# Unity preview feasibility retest

13 December 2026 · Windows account `pici\yousra`

Unity Editor 6000.3.24f1 rendered and saved a verified 512×512 PNG in graphics-enabled batch mode using the assigned Unity Personal entitlement. The capture took **783 ms** inside the Editor and the process took **50.399 s** end to end, including **27.603 s** of initial asset refresh. Unity exited with code 0. The PNG was decoded and visually checked. [Rendered cube](cube-preview.png) · [Successful Editor log](cube-render-verified.log) · [Trusted C# fixture](ArcaCubeProbe.cs)

## Environment and mode comparison

Unity Hub 4.0.3 was running from its Windows Store installation. The Editor executable was `C:\Program Files\Unity\Hub\Editor\6000.3.24f1-x86_64\Editor\Unity.exe`. The disposable project was `C:\Users\yousra\Desktop\My project`. Its graphics settings have no custom render pipeline asset and its manifest declares no SRP package, confirming Built-In. A second, older project with the same name had URP settings and was excluded.

| Mode | Observed result |
| --- | --- |
| Normal Editor | The open project loaded SampleScene. The log reported Unity Personal, `BatchMode: 0`, and Direct3D 11 on Intel HD Graphics 5500. The existing normal startup was observed without a stopwatch. [Normal Editor log](normal-editor.log) |
| Batch with `-nographics` | Unity Personal resolved and Unity initialized the Null graphics device. The initial asset refresh timed out at 125.884 s. [No-graphics log](batch-nographics.log) |
| Batch with graphics | The first launch on the prior scratch path exited 1 after 3.122 s, without a licensing rejection. A fresh stock-template copy initialized D3D11 but timed out at 185.666 s. The package manager recorded a 152.917 s package resolution. A cold retry with Package Manager disabled also timed out. [First graphics log](batch-graphics.log) · [Fresh initialization log](cube-render.log) · [No-UPM initial log](cube-render-no-upm.log) |
| Graphics-enabled batch with warm scratch cache | The first warm run reached the trusted method but rejected a blank frame. Assigning the camera explicitly to the isolated preview scene fixed that test. The corrected run generated the PNG and exited 0. [First warm log](cube-render-warm.log) · [Successful Editor log](cube-render-verified.log) |
| Interactive extension | The temporary one-shot extension ran in the already open disposable Editor with `batch=False` and Direct3D11. That trial used the earlier camera setup and rejected the blank frame. The corrected fixture retains the menu entry. [Interactive trial log](interactive-render.log) |

This retest supersedes the previous licensing blocker for this machine and Windows account. The current logs resolve Unity Personal and do not contain the earlier missing `com.unity.editor.headless` error. Batch capture succeeded with regular Unity licensing and a graphics device. The successful primitive test disabled Package Manager with `-noUpm` because the cube fixture has no package dependencies. Cold package restoration and package-dependent asset rendering remain outside what this test establishes. [Unity 6000.3 command-line documentation](https://docs.unity.com/en-us/engine/6000.3/manual/unity-editor/command-line-arguments/editor)

## Reproducing the validated capture

In a scratch copy of the disposable Built-In project, place the fixture under `Assets/Editor` and run the licensed 6000.3.24f1 Editor under the same Windows account.

```text
Unity.exe -batchmode -quit -noUpm -force-d3d11 -job-worker-count 2
  -projectPath "<scratch project>" -executeMethod ArcaCubeProbe.Render
  -arcaCubeOutput "<output>.png" -logFile "<output>.log"
```

Use a single command line. The fixture creates a Unity cube, lights and a camera in a temporary preview scene. It binds the camera to that scene, renders a 512×512 target, reads the pixels back, checks the foreground against the background, and writes the PNG. The output is 10,189 bytes with SHA-256 `BA27921E39423345DB55AD2FA99D75F9AA3C96596267529D237D7801F9FF93E0`. [Unity camera scene API](https://docs.unity.com/en-us/engine/6000.3/script-reference/unityengine/camera/scene)

Only the disposable test project and its scratch copies participated. The temporary interactive extension was removed afterward. No TopDownEngine assets or scripts participated, and the ARCA worker was outside the scope of this test.
