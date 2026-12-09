import { renderLandingTemplate } from './templates/landing-template.js';
import { setupHeader, setupMetrics } from './landing-common.js';
import { setupStory } from './landing-3d.js';

function setupLandingReveals(container) {
    if (!('IntersectionObserver' in window) || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const sections = new Set(container.querySelectorAll('#main > .access-section, #main > .network-section, #main > .about-link, .site-footer'));
    document.querySelectorAll('.site-footer').forEach(section => sections.add(section));
    if (!sections.size) return;

    const observer = new IntersectionObserver(entries => {
        entries.forEach(entry => {
            if (!entry.isIntersecting) return;
            entry.target.classList.add('is-revealed');
            observer.unobserve(entry.target);
        });
    }, { threshold: 0.12, rootMargin: '0px 0px -48px 0px' });

    sections.forEach(section => section.classList.add('scroll-reveal'));
    document.documentElement.classList.add('landing-reveal-ready');
    sections.forEach(section => observer.observe(section));
}

const root = document.getElementById('landing-root') || document.getElementById('landing-app');
const logo = document.querySelector('link[rel="icon"]')?.getAttribute('href') || '/assets/aitogy.png';

if (root) {
    root.innerHTML = renderLandingTemplate(logo);
    setupHeader();
    setupMetrics();
    setupLandingReveals(root);
    try {
        setupStory();
    } catch (e) {
        console.warn('3D story engine init skipped:', e);
    }
}
