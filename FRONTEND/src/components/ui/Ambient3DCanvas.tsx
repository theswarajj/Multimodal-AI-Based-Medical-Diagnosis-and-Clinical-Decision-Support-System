import React, { useEffect, useRef } from 'react';
import * as THREE from 'three';

/**
 * Ambient3DCanvas — Subtle Three.js WebGL spatial constellation & twin telemetry rings
 * rendering softly behind frosted clinical glass surfaces across all portals.
 * Uses GPU instancing / lightweight primitives and pauses gracefully on reduced-motion.
 */
export const Ambient3DCanvas: React.FC<{ variant?: 'clinical' | 'admin' | 'auth' }> = ({
  variant = 'clinical',
}) => {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const prefersReducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    let renderer: THREE.WebGLRenderer | null = null;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: false,
        alpha: true,
        powerPreference: 'low-power',
      });
    } catch {
      return;
    }

    try {
      const width = container.clientWidth || window.innerWidth;
      const height = container.clientHeight || window.innerHeight;
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.2));
      renderer.setSize(width, height);
      renderer.setClearColor(0x000000, 0);
      container.appendChild(renderer.domElement);

      const scene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(42, width / Math.max(height, 1), 0.1, 100);
      camera.position.set(0, 0, 12);

      const root = new THREE.Group();
      root.position.set(variant === 'auth' ? 0 : 2.8, variant === 'auth' ? 0.2 : 0.4, 0);
      scene.add(root);

      // Primary precision orbital torus ring (ruby crimson)
      const ringGeo1 = new THREE.TorusGeometry(3.4, 0.016, 12, 120);
      const ringMat1 = new THREE.MeshBasicMaterial({
        color: variant === 'admin' ? 0x1e293b : 0xc8102e,
        transparent: true,
        opacity: 0.14,
      });
      const ring1 = new THREE.Mesh(ringGeo1, ringMat1);
      ring1.rotation.set(0.65, 0.25, 0.15);
      root.add(ring1);

      // Secondary precision orbital ring (graphite metallic silver)
      const ringGeo2 = new THREE.TorusGeometry(4.4, 0.012, 10, 140);
      const ringMat2 = new THREE.MeshBasicMaterial({
        color: 0x64748b,
        transparent: true,
        opacity: 0.11,
      });
      const ring2 = new THREE.Mesh(ringGeo2, ringMat2);
      ring2.rotation.set(-0.55, 0.72, 0.35);
      root.add(ring2);

      // Delicate isometric geometric core shell (wireframe icosahedron)
      const coreGeo = new THREE.IcosahedronGeometry(1.75, 1);
      const wireGeo = new THREE.WireframeGeometry(coreGeo);
      const wireMat = new THREE.LineBasicMaterial({
        color: 0xc8102e,
        transparent: true,
        opacity: 0.085,
      });
      const coreWire = new THREE.LineSegments(wireGeo, wireMat);
      root.add(coreWire);

      // Biomolecular / neural particle constellation
      const count = 72;
      const posArr = new Float32Array(count * 3);
      const colorArr = new Float32Array(count * 3);
      const cCrimson = new THREE.Color(0xc8102e);
      const cSlate = new THREE.Color(0x475569);

      for (let i = 0; i < count; i++) {
        const phi = Math.acos(1 - (2 * (i + 0.5)) / count);
        const theta = Math.PI * (1 + Math.sqrt(5)) * i;
        const rad = 2.6 + (i % 5) * 0.65;
        posArr[i * 3] = rad * Math.sin(phi) * Math.cos(theta);
        posArr[i * 3 + 1] = rad * Math.sin(phi) * Math.sin(theta) * 0.78;
        posArr[i * 3 + 2] = rad * Math.cos(phi);

        const c = i % 3 === 0 ? cCrimson : cSlate;
        colorArr[i * 3] = c.r;
        colorArr[i * 3 + 1] = c.g;
        colorArr[i * 3 + 2] = c.b;
      }

      const ptGeo = new THREE.BufferGeometry();
      ptGeo.setAttribute('position', new THREE.BufferAttribute(posArr, 3));
      ptGeo.setAttribute('color', new THREE.BufferAttribute(colorArr, 3));
      const ptMat = new THREE.PointsMaterial({
        size: 0.075,
        vertexColors: true,
        transparent: true,
        opacity: 0.34,
      });
      const points = new THREE.Points(ptGeo, ptMat);
      root.add(points);

      let targetX = 0;
      let targetY = 0;
      const handlePointer = (e: PointerEvent) => {
        const nx = e.clientX / Math.max(window.innerWidth, 1) - 0.5;
        const ny = e.clientY / Math.max(window.innerHeight, 1) - 0.5;
        targetX = nx * 0.45;
        targetY = -ny * 0.32;
      };
      window.addEventListener('pointermove', handlePointer, { passive: true });

      const handleResize = () => {
        if (!container || !renderer) return;
        const w = container.clientWidth || window.innerWidth;
        const h = container.clientHeight || window.innerHeight;
        camera.aspect = w / Math.max(h, 1);
        camera.updateProjectionMatrix();
        renderer.setSize(w, h);
      };
      window.addEventListener('resize', handleResize);

      let rafId = 0;
      let lastDrawTime = 0;
      let isTabHidden = typeof document !== 'undefined' ? document.hidden : false;
      const clock = new THREE.Clock();

      const renderFrame = (now = 0) => {
        if (!prefersReducedMotion) {
          rafId = requestAnimationFrame(renderFrame);
        }
        if (isTabHidden) return;
        if (now && lastDrawTime && now - lastDrawTime < 34) {
          return;
        }
        lastDrawTime = now || performance.now();

        const t = clock.getElapsedTime();
        if (!prefersReducedMotion) {
          ring1.rotation.z = t * 0.065;
          ring1.rotation.y = 0.25 + Math.sin(t * 0.18) * 0.08;
          ring2.rotation.z = -t * 0.048;
          ring2.rotation.x = -0.55 + Math.cos(t * 0.15) * 0.07;
          coreWire.rotation.y = t * 0.09;
          coreWire.rotation.x = t * 0.04;
          points.rotation.y = t * 0.035;
          root.rotation.y += (targetX - root.rotation.y) * 0.035;
          root.rotation.x += (targetY - root.rotation.x) * 0.035;
        }
        renderer?.render(scene, camera);
      };

      const handleVisibility = () => {
        isTabHidden = document.hidden;
      };
      document.addEventListener('visibilitychange', handleVisibility);

      renderFrame();

      return () => {
        cancelAnimationFrame(rafId);
        document.removeEventListener('visibilitychange', handleVisibility);
        window.removeEventListener('pointermove', handlePointer);
        window.removeEventListener('resize', handleResize);
        ringGeo1.dispose();
        ringMat1.dispose();
        ringGeo2.dispose();
        ringMat2.dispose();
        coreGeo.dispose();
        wireGeo.dispose();
        wireMat.dispose();
        ptGeo.dispose();
        ptMat.dispose();
        if (renderer) {
          renderer.dispose();
          if (renderer.domElement.parentNode === container) {
            container.removeChild(renderer.domElement);
          }
        }
      };
    } catch {
      try {
        renderer?.dispose();
        if (renderer && renderer.domElement.parentNode === container) {
          container.removeChild(renderer.domElement);
        }
      } catch {
        // gracefully degrade to pure CSS aurora background
      }
      return;
    }
  }, [variant]);

  return (
    <div
      ref={containerRef}
      aria-hidden="true"
      className="pointer-events-none fixed inset-0 z-0 overflow-hidden opacity-90"
    />
  );
};
