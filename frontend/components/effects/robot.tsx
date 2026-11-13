"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type * as ThreeTypes from "three";
import { cn } from "@/lib/utils";

function SplineScene({
  scene,
  onError,
}: {
  scene: string;
  onError: () => void;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let active = true;
    let viewer: HTMLElement | null = null;
    const mount = () => {
      if (!active || !customElements.get("spline-viewer")) return;
      viewer = document.createElement("spline-viewer");
      viewer.setAttribute("url", scene);
      viewer.setAttribute("loading-anim", "true");
      viewer.style.width = "100%";
      viewer.style.height = "100%";
      viewer.addEventListener("error", onError);
      host.replaceChildren(viewer);
    };
    const selector = 'script[data-skillora-spline-viewer="2.0.75"]';
    let script = document.querySelector<HTMLScriptElement>(selector);
    const existing = Boolean(script);
    if (!customElements.get("spline-viewer")) {
      if (!script) {
        script = document.createElement("script");
        script.src =
          "https://unpkg.com/@splinetool/viewer@2.0.75/build/spline-viewer.js";
        script.async = true;
        script.dataset.skilloraSplineViewer = "2.0.75";
      }
      script.addEventListener("load", mount);
      script.addEventListener("error", onError);
      if (!existing) document.head.appendChild(script);
    } else mount();
    return () => {
      active = false;
      script?.removeEventListener("load", mount);
      script?.removeEventListener("error", onError);
      viewer?.removeEventListener("error", onError);
      viewer?.remove();
    };
  }, [scene, onError]);
  return (
    <div className="robot-scene" ref={hostRef} aria-hidden="true">
      <div className="robot-skeleton" />
    </div>
  );
}

export function Robot({
  className,
  variant = "landing",
}: {
  className?: string;
  variant?: "landing" | "auth" | "empty";
}) {
  const [ready, setReady] = useState(false);
  const scene = process.env.NEXT_PUBLIC_SPLINE_SCENE || null;
  const [sceneFailed, setSceneFailed] = useState(false);
  const onSplineError = useCallback(() => setSceneFailed(true), []);
  useEffect(() => {
    const timer = window.setTimeout(() => setReady(true), 240);
    return () => window.clearTimeout(timer);
  }, []);
  if (!ready)
    return (
      <div
        className={cn("robot-frame", `robot-${variant}`, className)}
        aria-hidden="true"
      >
        <div className="robot-skeleton" />
      </div>
    );
  return (
    <div
      className={cn("robot-frame", `robot-${variant}`, className)}
      aria-hidden="true"
    >
      {scene && !sceneFailed ? (
        <SplineScene scene={scene} onError={onSplineError} />
      ) : (
        <ProceduralRobot />
      )}
    </div>
  );
}

function ProceduralRobot() {
  const hostRef = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let mounted = true;
    let renderer: ThreeTypes.WebGLRenderer | undefined;
    let raf = 0;
    const host = hostRef.current;
    if (!host) return;
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    const setup = async (): Promise<(() => void) | undefined> => {
      try {
        const THREE = await import("three");
        if (!mounted || !host) return;
        const scene = new THREE.Scene();
        const camera = new THREE.PerspectiveCamera(30, 1, 0.1, 50);
        camera.position.set(0, 0, 8.2);
        renderer = new THREE.WebGLRenderer({
          alpha: true,
          antialias: true,
          powerPreference: "low-power",
        });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
        renderer.setSize(host.clientWidth || 440, host.clientHeight || 620);
        renderer.outputColorSpace = THREE.SRGBColorSpace;
        host.appendChild(renderer.domElement);
        scene.add(new THREE.AmbientLight(0xdde7ff, 1.8));
        const key = new THREE.DirectionalLight(0x9fb9ff, 3);
        key.position.set(-3, 5, 5);
        scene.add(key);
        const rim = new THREE.PointLight(0x00dfc1, 18, 12);
        rim.position.set(3, 0, 4);
        scene.add(rim);
        const body = new THREE.Group();
        scene.add(body);
        const shell = new THREE.MeshStandardMaterial({
          color: 0xd5dce9,
          metalness: 0.32,
          roughness: 0.26,
        });
        const shadow = new THREE.MeshStandardMaterial({
          color: 0x252d3d,
          metalness: 0.38,
          roughness: 0.35,
        });
        const accent = new THREE.MeshStandardMaterial({
          color: 0x00dfc1,
          emissive: 0x00dfc1,
          emissiveIntensity: 3,
          metalness: 0.15,
          roughness: 0.2,
        });
        const dark = new THREE.MeshStandardMaterial({
          color: 0x061218,
          emissive: 0x07161b,
          roughness: 0.22,
        });
        const sphere = (
          scale: [number, number, number],
          material: ThreeTypes.Material,
          position: [number, number, number],
          parent: ThreeTypes.Object3D = body,
        ) => {
          const mesh = new THREE.Mesh(
            new THREE.SphereGeometry(1, 32, 24),
            material,
          );
          mesh.scale.set(...scale);
          mesh.position.set(...position);
          parent.add(mesh);
          return mesh;
        };
        const head = new THREE.Group();
        head.position.y = 1.14;
        body.add(head);
        sphere([1.1, 0.86, 0.76], shell, [0, 0, 0], head);
        sphere([0.88, 0.37, 0.2], dark, [0, -0.02, 0.68], head);
        sphere([0.13, 0.13, 0.1], accent, [-0.31, 0.01, 0.85], head);
        sphere([0.13, 0.13, 0.1], accent, [0.31, 0.01, 0.85], head);
        sphere([0.43, 0.035, 0.035], accent, [0, -0.2, 0.88], head);
        sphere([0.65, 0.78, 0.48], shell, [0, -1.02, 0]);
        sphere([0.4, 0.32, 0.07], shadow, [0, -0.88, 0.49]);
        sphere([0.11, 0.11, 0.09], accent, [0, -0.88, 0.57]);
        const handL = sphere([0.29, 0.35, 0.31], shell, [-1.22, -0.88, 0.15]);
        const handR = sphere([0.29, 0.35, 0.31], shell, [1.22, -0.88, 0.15]);
        const armL = sphere([0.16, 0.45, 0.17], shadow, [-0.79, -0.71, 0.02]);
        armL.rotation.z = 0.28;
        const armR = sphere([0.16, 0.45, 0.17], shadow, [0.79, -0.71, 0.02]);
        armR.rotation.z = -0.28;
        const halo = new THREE.Mesh(
          new THREE.TorusGeometry(1.28, 0.014, 8, 100),
          new THREE.MeshBasicMaterial({
            color: 0x00dfc1,
            transparent: true,
            opacity: 0.38,
          }),
        );
        halo.position.set(0, 1.13, -0.2);
        body.add(halo);
        const stars = new THREE.Group();
        scene.add(stars);
        for (let i = 0; i < 14; i++) {
          const dot = new THREE.Mesh(
            new THREE.SphereGeometry(0.018 + (i % 3) * 0.006, 8, 8),
            new THREE.MeshBasicMaterial({
              color: i % 2 ? 0x2e5bff : 0x49fcdd,
              transparent: true,
              opacity: 0.75,
            }),
          );
          const a = (i / 14) * Math.PI * 2;
          dot.position.set(
            Math.cos(a) * (2 + (i % 4) * 0.16),
            Math.sin(a) * (1.7 + (i % 3) * 0.12),
            -0.1,
          );
          stars.add(dot);
        }
        let targetX = 0;
        let targetY = 0;
        let yaw = 0;
        let pitch = 0;
        const onPointer = (event: PointerEvent) => {
          targetX = Math.max(
            -0.61,
            Math.min(0.61, (event.clientX / window.innerWidth - 0.5) * 1.22),
          );
          targetY = Math.max(
            -0.35,
            Math.min(0.35, (event.clientY / window.innerHeight - 0.5) * 0.7),
          );
        };
        window.addEventListener("pointermove", onPointer, { passive: true });
        const resize = new ResizeObserver(() => {
          if (!renderer || !host) return;
          const w = Math.max(1, host.clientWidth);
          const h = Math.max(1, host.clientHeight);
          renderer.setSize(w, h);
          camera.aspect = w / h;
          camera.updateProjectionMatrix();
        });
        resize.observe(host);
        camera.aspect = (host.clientWidth || 440) / (host.clientHeight || 620);
        camera.updateProjectionMatrix();
        const clock = new THREE.Clock();
        const draw = () => {
          if (!mounted || !renderer) return;
          const time = clock.getElapsedTime();
          yaw += (targetX - yaw) * 0.08;
          pitch += (targetY - pitch) * 0.08;
          if (!reduced) {
            head.rotation.y = yaw;
            head.rotation.x = pitch;
            body.position.y = Math.sin(time * 0.75) * 0.065;
            handL.position.y = -0.88 + Math.sin(time * 1.4) * 0.035;
            handR.position.y = -0.88 + Math.sin((time + 1.1) * 1.4) * 0.035;
            stars.rotation.z = time * 0.035;
          }
          renderer.render(scene, camera);
          if (!reduced) raf = window.requestAnimationFrame(draw);
        };
        draw();
        return () => {
          window.removeEventListener("pointermove", onPointer);
          resize.disconnect();
          window.cancelAnimationFrame(raf);
          renderer?.dispose();
          renderer?.domElement.remove();
          scene.traverse((object) => {
            if (object instanceof THREE.Mesh) {
              object.geometry.dispose();
              const materials = Array.isArray(object.material)
                ? object.material
                : [object.material];
              materials.forEach((material) => material.dispose());
            }
          });
        };
      } catch {
        if (mounted) setFailed(true);
        return undefined;
      }
    };
    let teardown: (() => void) | undefined;
    void setup().then((dispose) => {
      teardown = dispose;
    });
    return () => {
      mounted = false;
      window.cancelAnimationFrame(raf);
      teardown?.();
      renderer?.dispose();
    };
  }, []);
  if (failed)
    return (
      <div
        className="css-robot"
        role="img"
        aria-label="Skillora's friendly AI robot"
      >
        <div className="css-robot-head">
          <i />
          <i />
          <b />
        </div>
        <div className="css-robot-body">
          <i />
        </div>
        <span className="css-robot-hand left" />
        <span className="css-robot-hand right" />
      </div>
    );
  return (
    <div className="procedural-robot" ref={hostRef}>
      <span className="robot-orbit" />
    </div>
  );
}
