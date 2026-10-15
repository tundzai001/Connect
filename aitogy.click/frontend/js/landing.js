import { renderLandingTemplate } from './templates/landing-template.js';
import { setupHeader, setupMetrics } from './landing-common.js';
import { setupStory } from './landing-3d.js';

const root = document.getElementById('landing-root') || document.getElementById('landing-app');
const logo = document.querySelector('link[rel="icon"]')?.getAttribute('href') || '/assets/aitogy.png';

if (root) {
    root.innerHTML = renderLandingTemplate(logo);
    setupHeader();
    setupMetrics();
    try {
        setupStory();
    } catch (e) {
        console.warn('3D story engine init skipped:', e);
    }
}
