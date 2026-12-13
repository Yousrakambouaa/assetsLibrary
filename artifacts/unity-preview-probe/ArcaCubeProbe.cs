using System;
using System.Diagnostics;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using Debug = UnityEngine.Debug;
using Object = UnityEngine.Object;

public static class ArcaCubeProbe
{
    private const int Size = 512;

    [MenuItem("Tools/ARCA/Render Test Cube")]
    public static void Render()
    {
        var args = Environment.GetCommandLineArgs();
        var outputIndex = Array.IndexOf(args, "-arcaCubeOutput");
        var output = outputIndex >= 0 && outputIndex + 1 < args.Length
            ? Path.GetFullPath(args[outputIndex + 1])
            : EditorUtility.SaveFilePanel("Save cube preview", "", "cube-preview.png", "png");
        if (string.IsNullOrEmpty(output))
            return;

        RenderTo(output);
    }

    public static void RenderTo(string output)
    {
        var timer = Stopwatch.StartNew();
        var previous = RenderTexture.active;
        var scene = default(Scene);
        RenderTexture target = null;
        Texture2D pixels = null;
        Material material = null;
        try
        {
            Debug.Log($"ARCA_CUBE_START batch={Application.isBatchMode} gfx={SystemInfo.graphicsDeviceType} pipeline={GraphicsSettings.currentRenderPipeline}");
            if (SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null)
                throw new InvalidOperationException("Unity has no rendering device.");
            if (GraphicsSettings.currentRenderPipeline != null)
                throw new InvalidOperationException("The cube probe requires Built-In Render Pipeline.");

            scene = EditorSceneManager.NewPreviewScene();
            var cube = GameObject.CreatePrimitive(PrimitiveType.Cube);
            SceneManager.MoveGameObjectToScene(cube, scene);
            var shader = Shader.Find("Standard");
            if (shader == null || !shader.isSupported)
                throw new InvalidOperationException("The Built-In Standard shader is unavailable.");
            material = new Material(shader);
            material.color = new Color(0.05f, 0.64f, 0.78f);
            material.SetFloat("_Glossiness", 0.25f);
            cube.GetComponent<Renderer>().sharedMaterial = material;

            AddLight(scene, new Vector3(42, -37, 0), 1.3f, new Color(1f, 0.95f, 0.89f));
            AddLight(scene, new Vector3(27, 115, 0), 0.48f, new Color(0.69f, 0.82f, 1f));

            var cameraObject = new GameObject("Probe camera");
            SceneManager.MoveGameObjectToScene(cameraObject, scene);
            var camera = cameraObject.AddComponent<Camera>();
            camera.scene = scene;
            camera.cameraType = CameraType.Preview;
            camera.forceIntoRenderTexture = true;
            camera.transform.position = new Vector3(3f, 2.4f, -4f);
            camera.transform.LookAt(Vector3.zero);
            camera.clearFlags = CameraClearFlags.SolidColor;
            camera.backgroundColor = new Color(0.13f, 0.15f, 0.21f);
            camera.orthographic = true;
            camera.orthographicSize = 1.15f;
            camera.allowHDR = false;
            target = new RenderTexture(Size, Size, 24, RenderTextureFormat.ARGB32);
            if (!target.Create())
                throw new InvalidOperationException("The 512 by 512 render target could not be created.");
            camera.targetTexture = target;
            camera.Render();

            RenderTexture.active = target;
            pixels = new Texture2D(Size, Size, TextureFormat.RGB24, false);
            pixels.ReadPixels(new Rect(0, 0, Size, Size), 0, 0);
            pixels.Apply();
            var center = pixels.GetPixel(Size / 2, Size / 2);
            var background = pixels.GetPixel(0, 0);
            if (Mathf.Abs(center.g - background.g) + Mathf.Abs(center.b - background.b) < 0.1f)
                throw new InvalidOperationException($"The cube is missing from the rendered frame. Center {center}, background {background}.");
            var png = pixels.EncodeToPNG();
            Directory.CreateDirectory(Path.GetDirectoryName(output));
            File.WriteAllBytes(output, png);
            Debug.Log($"ARCA_CUBE_SUCCESS size={Size}x{Size} bytes={png.Length} render_ms={timer.ElapsedMilliseconds}");
        }
        finally
        {
            RenderTexture.active = previous;
            if (scene.IsValid())
                EditorSceneManager.ClosePreviewScene(scene);
            if (pixels != null) Object.DestroyImmediate(pixels);
            if (target != null) Object.DestroyImmediate(target);
            if (material != null) Object.DestroyImmediate(material);
        }
    }

    private static void AddLight(Scene scene, Vector3 rotation, float intensity, Color color)
    {
        var obj = new GameObject("Probe light");
        SceneManager.MoveGameObjectToScene(obj, scene);
        var light = obj.AddComponent<Light>();
        light.type = LightType.Directional;
        light.intensity = intensity;
        light.color = color;
        obj.transform.rotation = Quaternion.Euler(rotation);
    }
}
