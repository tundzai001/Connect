import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { BLENDER_META, decodeBlenderGLB } from './blender-assets.js';

export function initLanding3D() {
    const canvas = document.getElementById('hero-3d-canvas');
    if (!canvas) return;

    // Check WebGL availability
    try {
        const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
        if (!gl) return;
    } catch (_) {
        return;
    }

    const container = canvas.parentElement;
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // Scene & Camera
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(38, canvas.clientWidth / canvas.clientHeight, 0.1, 50);

    // Renderer
    const renderer = new THREE.WebGLRenderer({
        canvas,
        alpha: true,
        antialias: true,
        powerPreference: 'high-performance',
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.25;

    // Lighting
    const ambientLight = new THREE.AmbientLight(0xdcfce7, 1.1);
    scene.add(ambientLight);

    const keyLight = new THREE.DirectionalLight(0x2dd4bf, 3.2);
    keyLight.position.set(3.5, 4.2, 4.0);
    scene.add(keyLight);

    const fillLight = new THREE.DirectionalLight(0x38bdf8, 1.8);
    fillLight.position.set(-4.0, 2.5, 3.0);
    scene.add(fillLight);

    const rimLight = new THREE.DirectionalLight(0xfacc15, 1.5);
    rimLight.position.set(0.0, -3.5, 2.5);
    scene.add(rimLight);

    // Root model holder
    const modelGroup = new THREE.Group();
    scene.add(modelGroup);

    // Animated objects references
    let ledAct = null;
    let ledEth = null;
    let dataPackets = null;
    let terminalPane = null;

    // Story Chapters Data
    const chapters = BLENDER_META.chapters || [];
    let currentChapterIndex = 0;

    // Camera positions & targets for smooth transition
    const defaultCam = chapters[0]?.camera || [1.85, 0.85, 1.35];
    const defaultTgt = chapters[0]?.target || [0.95, 0.18, 0.25];

    const camPos = new THREE.Vector3(...defaultCam);
    const targetCamPos = new THREE.Vector3(...defaultCam);
    const lookAtPos = new THREE.Vector3(...defaultTgt);
    const targetLookAt = new THREE.Vector3(...defaultTgt);

    camera.position.copy(camPos);
    camera.lookAt(lookAtPos);

    // Interaction states
    let isDragging = false;
    let prevMouseX = 0;
    let prevMouseY = 0;
    let orbitYaw = 0;
    let orbitPitch = 0;
    let autoRotate = !reducedMotion;
    let mouseParallaxX = 0;
    let mouseParallaxY = 0;

    // Telemetry presets per chapter
    const telemetries = [
        '<i class="dot online"></i> CPU 6% · RAM 184MB/4GB · SoC 41.5°C · Linux 6.6',
        '<i class="dot online"></i> WebRTC DataChannel: DIRECT (P2P) · 14ms · Ports: 0',
        '<i class="dot online"></i> Signaling: Sovereign TLS · Mã hóa: DTLS-SRTP · COTURN Relay',
        '<i class="dot online"></i> Shell: Bash v5.2 · root/admin · Sẵn sàng tương tác',
    ];

    function updateStoryUI(idx) {
        currentChapterIndex = idx;
        const chap = chapters[idx];
        if (!chap) return;

        // Update active button
        const buttons = document.querySelectorAll('.story-step-btn');
        buttons.forEach((btn, i) => {
            const active = i === idx;
            btn.classList.toggle('is-active', active);
            btn.setAttribute('aria-selected', String(active));
        });

        // Update story card
        const badge = document.getElementById('story-badge');
        const title = document.getElementById('story-title');
        const desc = document.getElementById('story-desc');
        const telem = document.getElementById('story-telemetry');

        if (badge) badge.textContent = `${chap.step} / ${chap.tag}`;
        if (title) title.textContent = chap.title;
        if (desc) desc.textContent = chap.desc;
        if (telem) telem.innerHTML = telemetries[idx] || '';

        // Update target camera & lookAt vectors
        targetCamPos.set(...chap.camera);
        targetLookAt.set(...chap.target);

        // Reset manual orbit offset when switching chapter
        orbitYaw *= 0.3;
        orbitPitch *= 0.3;
    }

    function goToChapter(idx) {
        if (idx < 0 || idx >= chapters.length) return;
        updateStoryUI(idx);
    }

    // Load 3D Model
    try {
        const loader = new GLTFLoader();
        const buffer = decodeBlenderGLB();
        loader.parse(buffer, '', (gltf) => {
            const obj = gltf.scene;
            modelGroup.add(obj);

            // Traverse and enhance objects
            obj.traverse((child) => {
                if (child.isMesh) {
                    if (child.name === 'RPi_LED_Act') ledAct = child;
                    if (child.name === 'RPi_Eth_LED_Act') ledEth = child;
                    if (child.name === 'Conduit_DataPackets') dataPackets = child;
                    if (child.name.startsWith('Terminal_')) terminalPane = child;

                    if (child.material) {
                        child.material.envMapIntensity = 1.0;
                    }
                }
            });

            // Mark canvas ready for smooth CSS crossfade
            canvas.classList.add('is-ready');
            if (container) container.classList.add('has-3d');
        }, (err) => {
            console.warn('3D model parse error:', err);
        });
    } catch (e) {
        console.warn('3D loader failed:', e);
    }

    // Hotspot projections
    const hotspots = [
        { id: 'hotspot-pi', anchor: new THREE.Vector3(0.95, 0.20, 0.25), chapter: 0 },
        { id: 'hotspot-tunnel', anchor: new THREE.Vector3(0.0, 0.12, 0.15), chapter: 1 },
        { id: 'hotspot-gw', anchor: new THREE.Vector3(-1.25, 0.35, 0.25), chapter: 2 },
        { id: 'hotspot-term', anchor: new THREE.Vector3(0.0, 0.85, -0.55), chapter: 3 },
    ];

    const tempV = new THREE.Vector3();
    function updateHotspots() {
        if (!container) return;
        const width = container.clientWidth;
        const height = container.clientHeight;

        hotspots.forEach((h) => {
            const el = document.getElementById(h.id);
            if (!el) return;

            tempV.copy(h.anchor);
            tempV.project(camera);

            const x = (tempV.x * 0.5 + 0.5) * width;
            const y = (-tempV.y * 0.5 + 0.5) * height;

            const visible = tempV.z < 1.0 && x >= 0 && x <= width && y >= 0 && y <= height;
            el.style.display = visible ? 'flex' : 'none';
            if (visible) {
                el.style.transform = `translate3d(${x}px, ${y}px, 0)`;
            }
        });
    }

    // Theme lighting adjustment
    function updateThemeLighting(theme) {
        const isDark = theme === 'dark' || document.documentElement.dataset.theme === 'dark';
        if (isDark) {
            ambientLight.color.setHex(0xdcfce7);
            ambientLight.intensity = 1.0;
            keyLight.color.setHex(0x2dd4bf);
            keyLight.intensity = 3.2;
            fillLight.color.setHex(0x38bdf8);
            fillLight.intensity = 1.8;
            renderer.toneMappingExposure = 1.25;
        } else {
            ambientLight.color.setHex(0xffffff);
            ambientLight.intensity = 1.4;
            keyLight.color.setHex(0x0f766e);
            keyLight.intensity = 2.4;
            fillLight.color.setHex(0x0284c7);
            fillLight.intensity = 1.4;
            renderer.toneMappingExposure = 1.1;
        }
    }
    window.addEventListener('themeChanged', (e) => updateThemeLighting(e.detail?.theme));
    updateThemeLighting(document.documentElement.dataset.theme);

    // Orbit Drag & Parallax Handlers
    canvas.addEventListener('mousedown', (e) => {
        isDragging = true;
        prevMouseX = e.clientX;
        prevMouseY = e.clientY;
        autoRotate = false;
    });

    window.addEventListener('mouseup', () => {
        isDragging = false;
    });

    window.addEventListener('mousemove', (e) => {
        if (isDragging) {
            const deltaX = e.clientX - prevMouseX;
            const deltaY = e.clientY - prevMouseY;
            prevMouseX = e.clientX;
            prevMouseY = e.clientY;

            orbitYaw += deltaX * 0.008;
            orbitPitch = Math.max(-0.45, Math.min(0.45, orbitPitch + deltaY * 0.006));
        } else if (!reducedMotion) {
            const rect = canvas.getBoundingClientRect();
            const relX = (e.clientX - rect.left) / rect.width - 0.5;
            const relY = (e.clientY - rect.top) / rect.height - 0.5;
            mouseParallaxX = relX * 0.35;
            mouseParallaxY = -relY * 0.25;
        }
    });

    // Touch support for mobile
    canvas.addEventListener('touchstart', (e) => {
        if (e.touches.length === 1) {
            isDragging = true;
            prevMouseX = e.touches[0].clientX;
            prevMouseY = e.touches[0].clientY;
            autoRotate = false;
        }
    }, { passive: true });

    canvas.addEventListener('touchmove', (e) => {
        if (isDragging && e.touches.length === 1) {
            const deltaX = e.touches[0].clientX - prevMouseX;
            const deltaY = e.touches[0].clientY - prevMouseY;
            prevMouseX = e.touches[0].clientX;
            prevMouseY = e.touches[0].clientY;

            orbitYaw += deltaX * 0.008;
            orbitPitch = Math.max(-0.45, Math.min(0.45, orbitPitch + deltaY * 0.006));
        }
    }, { passive: true });

    canvas.addEventListener('touchend', () => {
        isDragging = false;
    });

    // Stepper Button Clicks
    document.addEventListener('click', (e) => {
        const stepBtn = e.target.closest('.story-step-btn');
        if (stepBtn) {
            const idx = parseInt(stepBtn.dataset.chapter, 10);
            if (!isNaN(idx)) goToChapter(idx);
            return;
        }

        const pin = e.target.closest('.hotspot-pin');
        if (pin) {
            const idx = parseInt(pin.dataset.chapter, 10);
            if (!isNaN(idx)) goToChapter(idx);
            return;
        }

        const autoBtn = e.target.closest('#btn-3d-autorotate');
        if (autoBtn) {
            autoRotate = !autoRotate;
            autoBtn.classList.toggle('is-active', autoRotate);
            autoBtn.setAttribute('aria-pressed', String(autoRotate));
            return;
        }

        const resetBtn = e.target.closest('#btn-3d-reset');
        if (resetBtn) {
            orbitYaw = 0;
            orbitPitch = 0;
            goToChapter(currentChapterIndex);
        }
    });

    // Resize Handler
    function onResize() {
        if (!container) return;
        const width = container.clientWidth;
        const height = container.clientHeight;
        if (!width || !height) return;

        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        renderer.setSize(width, height, false);
    }
    window.addEventListener('resize', onResize);
    onResize();

    // Main Animation Loop
    let clock = new THREE.Clock();
    function animate() {
        requestAnimationFrame(animate);

        const delta = clock.getDelta();
        const elapsed = clock.getElapsedTime();

        // Model micro animations
        if (ledAct) {
            // Blinking green LED
            const blink = Math.sin(elapsed * 9.0) > 0.2;
            ledAct.visible = blink;
        }
        if (ledEth) {
            // Irregular network packet LED flicker
            const flicker = Math.sin(elapsed * 17.0) * Math.cos(elapsed * 23.0) > 0.1;
            ledEth.visible = flicker;
        }
        if (dataPackets) {
            // Traveling data packets pulse
            const pulse = 0.5 + 0.5 * Math.sin(elapsed * 4.0);
            if (dataPackets.material && dataPackets.material.emissiveIntensity !== undefined) {
                dataPackets.material.emissiveIntensity = 2.0 + pulse * 3.0;
            }
        }
        if (terminalPane && !reducedMotion) {
            // Subtle floating bob
            terminalPane.position.y = Math.sin(elapsed * 1.8) * 0.012;
        }

        // Idle Auto-Rotation
        if (autoRotate && !isDragging) {
            orbitYaw += delta * 0.12;
        }

        // Camera smooth damping towards target
        const lerpFactor = Math.min(1, delta * 3.5);
        camPos.lerp(targetCamPos, lerpFactor);
        lookAtPos.lerp(targetLookAt, lerpFactor);

        // Apply orbit and parallax offsets
        const finalCamX = camPos.x + Math.sin(orbitYaw) * 1.8 + mouseParallaxX;
        const finalCamY = camPos.y + orbitPitch + mouseParallaxY;
        const finalCamZ = camPos.z + Math.cos(orbitYaw) * 1.8 - 1.8;

        camera.position.set(finalCamX, finalCamY, finalCamZ);
        camera.lookAt(lookAtPos.x, lookAtPos.y, lookAtPos.z);

        renderer.render(scene, camera);
        updateHotspots();
    }

    animate();
    updateStoryUI(0);
}
