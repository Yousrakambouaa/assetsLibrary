using System;
using System.Diagnostics;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using Object = UnityEngine.Object;
using Debug = UnityEngine.Debug;

public static class ArcaStaticPreview
{
    [Serializable] private class Batch { public Task[] tasks; }
    [Serializable] private class Task { public string asset, mode, output; }
    private const int Size = 512;
    private const int FrameRate = 24;
    private const int MaxFrames = 96;

    public static void Run()
    {
        var args = Environment.GetCommandLineArgs();
        int index = Array.IndexOf(args, "-arcaManifest");
        if (index < 0 || index + 1 >= args.Length || !Application.isBatchMode ||
            SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null || GraphicsSettings.currentRenderPipeline != null)
            throw new InvalidOperationException("A graphics-enabled Built-In batch run is required.");
        var batch = JsonUtility.FromJson<Batch>(File.ReadAllText(args[index + 1]));
        Debug.Log($"ARCA_BATCH version={Application.unityVersion} gpu={SystemInfo.graphicsDeviceType} count={batch.tasks.Length}");
        for (int i = 0; i < batch.tasks.Length; i++)
        {
            var watch = Stopwatch.StartNew();
            try
            {
                Render(batch.tasks[i]);
                Debug.Log($"ARCA_CAPTURE index={i} elapsed_ms={watch.ElapsedMilliseconds}");
            }
            catch (Exception error)
            {
                Debug.LogError($"ARCA_CAPTURE_FAILED index={i} {error.Message}");
            }
        }
    }

    private static void Render(Task task)
    {
        var scene = EditorSceneManager.NewPreviewScene();
        RenderTexture target = null;
        Texture2D pixels = null;
        Texture2D display = null;
        var previous = RenderTexture.active;
        try
        {
            GameObject root;
            if (task.mode == "material")
            {
                var material = AssetDatabase.LoadAssetAtPath<Material>(task.asset);
                if (material == null || material.shader == null || material.shader.name != "Standard" ||
                    !material.shader.isSupported)
                    throw new InvalidOperationException("Built-In Standard material could not be loaded.");
                root = GameObject.CreatePrimitive(PrimitiveType.Sphere);
                root.GetComponent<Renderer>().sharedMaterial = material;
            }
            else
            {
                var source = AssetDatabase.LoadAssetAtPath<GameObject>(task.asset);
                if (source == null || GameObjectUtility.GetMonoBehavioursWithMissingScriptCount(source) > 0)
                    throw new InvalidOperationException("Unity could not load the verified asset.");
                root = Object.Instantiate(source);
            }
            SceneManager.MoveGameObjectToScene(root, scene);
            var renderers = root.GetComponentsInChildren<Renderer>();
            if (renderers.Length == 0)
                throw new InvalidOperationException("No active renderers were found.");
            var systems = root.GetComponentsInChildren<ParticleSystem>();
            var bounds = BoundsOf(renderers);
            int frameCount = 0;
            bool looping = false, truncated = false;
            if (systems.Length > 0)
            {
                float duration = 0;
                foreach (var system in systems)
                {
                    var main = system.main;
                    looping |= main.loop;
                    duration = Mathf.Max(duration, CurveUpper(main.startDelay) + main.duration +
                        (main.loop ? 0 : CurveUpper(main.startLifetime)));
                    system.Stop(false, ParticleSystemStopBehavior.StopEmittingAndClear);
                    system.useAutoRandomSeed = false;
                    if (system.randomSeed == 0) system.randomSeed = 41873;
                }
                Bounds? measured = null;
                truncated = duration > (float)MaxFrames / FrameRate;
                frameCount = Mathf.Clamp(Mathf.CeilToInt(duration * FrameRate), 2, MaxFrames);
                for (int frame = 0; frame < frameCount; frame++)
                {
                    Step(systems, frame);
                    var sample = ParticleBounds(systems);
                    if (!sample.HasValue) continue;
                    var aggregate = measured ?? sample.Value;
                    aggregate.Encapsulate(sample.Value);
                    measured = aggregate;
                }
                if (measured.HasValue) bounds = measured.Value;
                Simulate(systems, 0.35f);
            }
            if (bounds.size.sqrMagnitude <= 0.000001f)
                throw new InvalidOperationException("The renderers have empty bounds.");

            AddLight(scene, new Vector3(38, -35, 0), task.mode == "model" ? 0.68f : 1.05f);
            AddLight(scene, new Vector3(20, 122, 0), task.mode == "model" ? 0.22f : 0.42f);
            var cameraObject = new GameObject("ARCA camera");
            SceneManager.MoveGameObjectToScene(cameraObject, scene);
            var camera = cameraObject.AddComponent<Camera>();
            camera.scene = scene;
            camera.cameraType = CameraType.Preview;
            camera.forceIntoRenderTexture = true;
            camera.orthographic = true;
            camera.orthographicSize = bounds.extents.magnitude * 1.13f;
            camera.transform.position = bounds.center + new Vector3(3f, 2.4f, -4f).normalized *
                (bounds.extents.magnitude * 4f + 0.1f);
            camera.transform.LookAt(bounds.center);
            camera.nearClipPlane = 0.001f;
            camera.farClipPlane = bounds.extents.magnitude * 9f + 1f;
            camera.clearFlags = CameraClearFlags.SolidColor;
            bool motion = systems.Length != 0;
            camera.backgroundColor = motion ? new Color32(34, 38, 49, 255) : new Color32(228, 229, 231, 255);
            camera.allowHDR = motion;
            target = motion
                ? new RenderTexture(Size, Size, 24, RenderTextureFormat.ARGBHalf, RenderTextureReadWrite.Linear)
                : new RenderTexture(Size, Size, 24, RenderTextureFormat.ARGB32);
            if (!target.Create()) throw new InvalidOperationException("Render target unavailable.");
            camera.targetTexture = target;
            pixels = new Texture2D(Size, Size, motion ? TextureFormat.RGBAFloat : TextureFormat.RGB24, false, motion);
            if (motion) display = new Texture2D(Size, Size, TextureFormat.RGBA32, false);
            WriteFrame(camera, target, pixels, display, task.output);
            if (systems.Length != 0)
            {
                var stem = Path.ChangeExtension(task.output, null);
                for (int i = 0; i < frameCount; i++)
                {
                    Step(systems, i);
                    WriteFrame(camera, target, pixels, display, stem + "-" + i + ".png");
                }
                File.WriteAllText(stem + ".motion", $"{frameCount} {(looping ? 1 : 0)} {(truncated ? 1 : 0)}");
            }
        }
        finally
        {
            RenderTexture.active = previous;
            EditorSceneManager.ClosePreviewScene(scene);
            if (pixels != null) Object.DestroyImmediate(pixels);
            if (display != null) Object.DestroyImmediate(display);
            if (target != null) Object.DestroyImmediate(target);
        }
    }

    private static void WriteFrame(Camera camera, RenderTexture target, Texture2D pixels, Texture2D display, string path)
    {
        camera.Render();
        RenderTexture.active = target;
        pixels.ReadPixels(new Rect(0, 0, Size, Size), 0, 0);
        pixels.Apply();
        if (display == null)
        {
            File.WriteAllBytes(path, pixels.EncodeToPNG());
            return;
        }

        // Compress the highlight range after blending. Scale all three channels
        // together so the display transform does not clip each channel separately.
        var colors = pixels.GetPixels();
        var output = new Color32[colors.Length];
        bool linear = QualitySettings.activeColorSpace == ColorSpace.Linear;
        for (int i = 0; i < colors.Length; i++)
        {
            var color = colors[i];
            float peak = Mathf.Max(Mathf.Max(color.r, color.g), Mathf.Max(color.b, 0f));
            float scale = peak <= 0.5f ? 1f : (1f - 0.25f / peak) / peak;
            color *= scale;
            color.a = 1f;
            output[i] = linear ? color.gamma : color;
        }
        display.SetPixels32(output);
        display.Apply();
        File.WriteAllBytes(path, display.EncodeToPNG());
    }

    private static float CurveUpper(ParticleSystem.MinMaxCurve curve)
    {
        if (curve.mode == ParticleSystemCurveMode.Constant) return curve.constant;
        if (curve.mode == ParticleSystemCurveMode.TwoConstants) return curve.constantMax;
        float upper = 0;
        for (int i = 0; i <= 32; i++)
            upper = Mathf.Max(upper, curve.Evaluate(i / 32f, 0), curve.Evaluate(i / 32f, 1));
        return upper;
    }

    private static void Step(ParticleSystem[] systems, int frame)
    {
        Simulate(systems, (frame + 1f) / FrameRate);
    }

    private static void Simulate(ParticleSystem[] systems, float time)
    {
        foreach (var system in systems)
            system.Simulate(time, false, true, true);
    }

    private static Bounds? ParticleBounds(ParticleSystem[] systems)
    {
        Bounds? result = null;
        foreach (var system in systems)
        {
            var particles = new ParticleSystem.Particle[Mathf.Min(system.particleCount, 4096)];
            var count = system.GetParticles(particles);
            var main = system.main;
            var space = main.simulationSpace == ParticleSystemSimulationSpace.Custom
                ? main.customSimulationSpace : system.transform;
            for (var i = 0; i < count; i++)
            {
                var particle = particles[i];
                var point = main.simulationSpace == ParticleSystemSimulationSpace.World || space == null
                    ? particle.position : space.TransformPoint(particle.position);
                var radius = Mathf.Max(0.002f, particle.GetCurrentSize(system));
                var box = new Bounds(point, Vector3.one * radius * 2f);
                var combined = result ?? box;
                combined.Encapsulate(box);
                result = combined;
            }
        }
        return result;
    }

    private static Bounds BoundsOf(Renderer[] renderers)
    {
        Bounds bounds = renderers[0].bounds;
        foreach (var renderer in renderers) bounds.Encapsulate(renderer.bounds);
        return bounds;
    }

    private static void AddLight(Scene scene, Vector3 angle, float strength)
    {
        var obj = new GameObject("ARCA light");
        SceneManager.MoveGameObjectToScene(obj, scene);
        var light = obj.AddComponent<Light>();
        light.type = LightType.Directional;
        light.intensity = strength;
        obj.transform.rotation = Quaternion.Euler(angle);
    }
}
