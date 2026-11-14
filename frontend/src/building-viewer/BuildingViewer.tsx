/*!
 * The MIT License
 * Copyright © 2010-2025 three.js authors
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 * The above copyright notice and this permission notice shall be included in
 * all copies or substantial portions of the Software.
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
 * THE SOFTWARE.
 */
import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { cutHeight, directions } from './model';
import type { BuildingAsset, ViewDirection } from './model';

interface Controls { view: (direction: ViewDirection) => void; floor: (id: string | null) => void }

/** Standalone React component: no session, API, map, finance, or global input state. */
export function BuildingViewer({ asset }: { asset: BuildingAsset }) {
  const host = useRef<HTMLDivElement>(null);
  const controls = useRef<Controls | null>(null);
  const [direction, setDirection] = useState<ViewDirection>('SE');
  const [floor, setFloor] = useState<string | null>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const element = host.current!;
    let disposed = false;
    let renderer: THREE.WebGLRenderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); }
    catch { setStatus('error'); return; }
    setStatus('loading'); setDirection('SE'); setFloor(null);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setClearColor(0x000000, 0);
    renderer.localClippingEnabled = true;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = .95;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    const canvas = renderer.domElement;
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', `${asset.title} 건축 샘플. 방향 및 층 선택 버튼으로 조작합니다.`);
    element.appendChild(canvas);
    const scene = new THREE.Scene();
    const camera = new THREE.OrthographicCamera(-15, 15, 12, -12, .01, 500);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x8a948d, 1.2));
    const sun = new THREE.DirectionalLight(0xffefd6, 2.5);
    sun.position.set(12, 25, 10); scene.add(sun);
    sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -25, right: 25, top: 25, bottom: -25, near: .1, far: 100 });
    sun.shadow.bias = -.0003; sun.shadow.normalBias = .03;
    const fill = new THREE.DirectionalLight(0xd6eafa, .6);
    fill.position.set(-15, 10, -12); scene.add(fill);
    const plane = new THREE.Plane(new THREE.Vector3(0, -1, 0), 100);
    let animation = 0;
    let extent = 15;
    let fullHeight = 100;
    let originY = 0;
    const target = new THREE.Vector3();
    let model: THREE.Group | null = null;
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const render = () => { if (!disposed) renderer.render(scene, camera); };
    const resize = () => {
      const width = element.clientWidth; const height = element.clientHeight;
      if (!width || !height) return;
      renderer.setSize(width, height);
      const aspect = width / height;
      const vertical = extent / Math.min(aspect, 1.4);
      camera.left = -vertical * aspect; camera.right = vertical * aspect;
      camera.top = vertical; camera.bottom = -vertical;
      camera.updateProjectionMatrix(); render();
    };
    const observer = new ResizeObserver(resize); observer.observe(element);
    const animate = (destination: THREE.Vector3, height: number) => {
      cancelAnimationFrame(animation);
      const startPosition = camera.position.clone();
      const startHeight = plane.constant;
      const start = performance.now();
      canvas.dataset.animating = 'true';
      const tick = (now: number) => {
        if (disposed) return;
        const progress = motion.matches ? 1 : Math.min(1, (now - start) / 850);
        const eased = progress * progress * (3 - 2 * progress);
        // Interpolate around the building; straight-line crossing would cut through it.
        const fromAngle = Math.atan2(startPosition.z, startPosition.x);
        const toAngle = Math.atan2(destination.z, destination.x);
        const delta = Math.atan2(Math.sin(toAngle - fromAngle), Math.cos(toAngle - fromAngle));
        const radius = THREE.MathUtils.lerp(Math.hypot(startPosition.x, startPosition.z), Math.hypot(destination.x, destination.z), eased);
        camera.position.set(Math.cos(fromAngle + delta * eased) * radius,
          THREE.MathUtils.lerp(startPosition.y, destination.y, eased), Math.sin(fromAngle + delta * eased) * radius);
        camera.lookAt(target);
        plane.constant = THREE.MathUtils.lerp(startHeight, height, eased);
        render();
        if (progress < 1) animation = requestAnimationFrame(tick);
        else { canvas.dataset.animating = 'false'; canvas.dataset.camera = camera.position.toArray().map(x => x.toFixed(3)).join(','); canvas.dataset.cut = plane.constant.toFixed(3); }
      };
      animation = requestAnimationFrame(tick);
    };
    const positionFor = (id: ViewDirection) => new THREE.Vector3(...directions.find(row => row.id === id)!.vector).multiplyScalar(extent * 2);
    let selectedDirection: ViewDirection = 'SE';
    let selectedFloor: string | null = null;
    controls.current = {
      view(id) { selectedDirection = id; animate(positionFor(id), cutHeight(asset, selectedFloor, fullHeight) - originY); },
      floor(id) { selectedFloor = id; animate(positionFor(selectedDirection), cutHeight(asset, id, fullHeight) - originY); },
    };
    const contextLost = (event: Event) => { event.preventDefault(); cancelAnimationFrame(animation); controls.current = null; setStatus('error'); };
    canvas.addEventListener('webglcontextlost', contextLost);
    const loader = new GLTFLoader();
    const loaded = (gltf: { scene: THREE.Group }) => {
      const object = gltf.scene;
      const release = () => object.traverse(node => {
        if (node instanceof THREE.Mesh) {
          node.geometry.dispose();
          const materials = Array.isArray(node.material) ? node.material : [node.material];
          materials.forEach(material => material.dispose());
        }
      });
      if (disposed) { release(); return; }
      model = object;
      const box = new THREE.Box3().setFromObject(model);
      const size = box.getSize(new THREE.Vector3());
      const centre = box.getCenter(new THREE.Vector3());
      originY = box.min.y; fullHeight = box.max.y + 1;
      model.position.set(-centre.x, -originY, -centre.z);
      const outlined: THREE.Mesh[] = [];
      model.traverse(node => {
        if (node instanceof THREE.Mesh) {
          node.castShadow = node.userData.ifcType !== 'IfcWindow'; node.receiveShadow = true;
          outlined.push(node);
          const materials = Array.isArray(node.material) ? node.material : [node.material];
          materials.forEach(material => { material.clippingPlanes = [plane]; material.clipShadows = true; });
        }
      });
      for (const mesh of outlined) {
        const edges = new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry, 35), new THREE.LineBasicMaterial({ color: 0x627368, transparent: true, opacity: .2, clippingPlanes: [plane] }));
        mesh.add(edges);
      }
      scene.add(model);
      const ground = new THREE.Mesh(new THREE.PlaneGeometry(90, 90), new THREE.ShadowMaterial({ opacity: .16 }));
      ground.rotation.x = -Math.PI / 2; ground.position.y = -.02; ground.receiveShadow = true;
      scene.add(ground);
      extent = Math.max(size.x, size.y, size.z) * .72;
      target.set(0, size.y * .35, 0);
      plane.constant = fullHeight - originY;
      camera.position.copy(positionFor('SE')); camera.lookAt(target);
      resize();
      canvas.dataset.ready = 'true'; canvas.dataset.animating = 'false';
      canvas.dataset.camera = camera.position.toArray().map(x => x.toFixed(3)).join(',');
      canvas.dataset.cut = plane.constant.toFixed(3);
      setStatus('ready');
    };
    const failed = () => { if (!disposed) { controls.current = null; setStatus('error'); } };
    // Decode embedded GLB without fetch(data:), retaining the app's connect-src 'self' CSP.
    if (asset.url.startsWith('data:')) {
      try {
        const encoded = asset.url.slice(asset.url.indexOf(',') + 1);
        const bytes = Uint8Array.from(atob(encoded), character => character.charCodeAt(0));
        loader.parse(bytes.buffer, '', loaded, failed);
      } catch { failed(); }
    } else {
      loader.load(asset.url, loaded, undefined, failed);
    }
    return () => {
      disposed = true; controls.current = null; cancelAnimationFrame(animation); observer.disconnect();
      canvas.removeEventListener('webglcontextlost', contextLost);
      scene.traverse(node => {
        if (node instanceof THREE.Mesh || node instanceof THREE.LineSegments) {
          node.geometry.dispose();
          (Array.isArray(node.material) ? node.material : [node.material]).forEach(material => material.dispose());
        }
      });
      sun.shadow.dispose();
      renderer.dispose(); renderer.forceContextLoss(); canvas.remove();
    };
  }, [asset, retry]);

  const ready = status === 'ready';
  return <div className="building-viewer">
    <div className="building-stage">
      <div className="building-stage-title"><span>BUILDING STUDY · 01</span><h3>{asset.title}</h3><p>외관과 층별 공간을 차례로 살펴보세요.</p></div>
      <div ref={host} className="building-canvas" />
      <div className="building-north" aria-label="샘플 좌표 기준 북쪽">N ↑<small>샘플 좌표</small></div>
      <div className="building-stage-caption">{directions.find(row => row.id === direction)?.label}에서 보기 · {asset.floors.find(row => row.id === floor)?.label ?? '건물 전체'}<span>고정 시점 · 자유 회전 없음</span></div>
      {status === 'loading' && <div className="building-overlay" role="status">건축 모델을 불러오는 중입니다…</div>}
      {status === 'error' && <div className="building-overlay" role="alert"><p>3D 모델을 표시할 수 없습니다.</p><p>브라우저의 그래픽 지원 또는 모델 로딩을 확인해주세요.</p><button onClick={() => setRetry(retry + 1)}>다시 시도</button></div>}
    </div>
    <aside className="building-controls" aria-label="건축 모델 보기 설정">
      <p className="eyebrow">01 / VIEWPOINT</p><h4>어느 방향에서 볼까요?</h4><p>네 방향에서 건물의 형태를 확인합니다.</p>
      <div className="building-direction-grid">{directions.map(row => <button key={row.id} disabled={!ready} aria-pressed={row.id === direction} onClick={() => { setDirection(row.id); controls.current?.view(row.id); }}><span>{row.id}</span>{row.label}</button>)}</div>
      <p className="eyebrow">02 / FLOOR SECTION</p><h4>층별로 들여다보기</h4><p>선택한 층의 위쪽을 잘라 내부를 봅니다.</p>
      <div className="building-floor-list">{[{ id: null, label: '건물 전체' }, ...asset.floors].map(row => <button key={row.id ?? 'all'} disabled={!ready} aria-pressed={row.id === floor} onClick={() => { setFloor(row.id); controls.current?.floor(row.id); }}><span>{row.label}</span><span aria-hidden="true">{row.id === floor ? '●' : '○'}</span></button>)}</div>
      <p className="building-section-note">바닥 위 1.2m 높이에서 자른 보기입니다. 세대·용도·면적 분석 결과를 의미하지 않습니다.</p>
      <button className="building-reset" disabled={!ready} onClick={() => { setDirection('SE'); setFloor(null); controls.current?.floor(null); controls.current?.view('SE'); }}>처음 시점으로</button>
    </aside>
    <footer className="building-attribution">{asset.attribution} · <a href={asset.sourceUrl} target="_blank" rel="noreferrer">모델 출처</a> · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a><br />표시를 위해 IFC→GLB 변환·축 변환·재질 단순화. 단면은 내부 벽·설비 형상을 자르는 표현이며 절단면 채움은 포함하지 않습니다.</footer>
  </div>;
}
