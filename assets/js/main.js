'use strict';

const commercialEmail = 'auberjustem0@gmail.com';
const legalPage = /\/legal\/[^/]+$/.test(location.pathname);
const base = legalPage ? '../' : '';
const currentPage = location.pathname.split('/').pop() || 'index.html';
const requestedLanguage = new URLSearchParams(location.search).get('lang');
let language = requestedLanguage === 'en' ? 'en' : 'fr';
const t = (fr, en) => `<span data-en="${en}">${fr}</span>`;
const logo = `<img src="${base}assets/img/logo.png" alt="" width="64" height="44"><span>aura<small>INVENTORY SOFTWARE</small></span>`;
const navLink = (file, fr, en, extra = '') => `<a href="${base}${file}" ${currentPage === file ? 'aria-current="page"' : ''} ${extra}>${t(fr, en)}</a>`;
const header = document.querySelector('[data-header]');
if (header) header.innerHTML = `<a class="skip-link" href="#main">${t('Aller au contenu', 'Skip to content')}</a><header class="site-header wrap" id="top"><a class="brand" href="${base}index.html" aria-label="Aura">${logo}</a><nav class="nav" id="main-nav" aria-label="Navigation">${navLink('features.html', 'Fonctionnalités', 'Features')}${navLink('index.html#use-cases', 'Cas d’usage', 'Use cases')}${navLink('pricing.html', 'Nos offres', 'Pricing')}${navLink('download.html', 'Ressources', 'Resources')}${navLink('contact.html', 'Contact', 'Contact')}${navLink('contact.html?topic=demo', 'Demander une démo ↗', 'Request a demo ↗', 'class="button small"')}</nav><div class="header-tools"><select class="language" aria-label="Langue / Language"><option value="fr">FR</option><option value="en">EN</option></select><button class="menu-toggle" type="button" aria-controls="main-nav" aria-expanded="false" aria-label="Menu"><span></span><span></span></button></div></header>`;
const footer = document.querySelector('[data-footer]');
if (footer) footer.innerHTML = `<footer class="footer"><div class="wrap footer-main"><div><a class="brand" href="${base}index.html">${logo}</a><p>${t('Moins de complexité.<br>Plus de place pour votre activité.', 'Less complexity.<br>More room for your business.')}</p><span class="tag">Aura_logiciel_inventoryversion1</span></div><div class="footer-column"><strong>${t('Le logiciel', 'The software')}</strong>${navLink('features.html', 'Fonctionnalités', 'Features')}<a href="${base}index.html#use-cases">${t('Cas d’usage', 'Use cases')}</a><a href="${base}index.html#about">${t('À propos', 'About')}</a>${navLink('pricing.html', 'Nos offres', 'Pricing')}${navLink('download.html', 'Ressources', 'Resources')}</div><div class="footer-column"><strong>${t('À vos côtés', 'Here to help')}</strong>${navLink('contact.html?topic=demo', 'Demander une démo', 'Request a demo')}${navLink('buy.html', 'Achat et activation', 'Purchase & activation')}<a href="mailto:${commercialEmail}">${t('Écrire par e-mail ↗', 'Send an email ↗')}</a></div><div class="footer-column"><strong>${t('Informations', 'Information')}</strong><a href="${base}legal/privacy.html">${t('Confidentialité', 'Privacy')}</a><a href="${base}legal/terms.html">${t('Conditions & mentions', 'Terms & legal notice')}</a><a href="${base}contact.html">${t('Projet international', 'International enquiries')}</a></div></div><div class="wrap footer-bottom"><span>© ${new Date().getFullYear()} Aura. ${t('Tous droits réservés.', 'All rights reserved.')}</span><span>${t('Votre activité. Une vision plus claire.', 'Your business. A clearer view.')}</span><a href="#top">${t('Retour en haut ↑', 'Back to top ↑')}</a></div></footer>`;

if (footer) {
    footer.querySelector('.footer-column:last-child').insertAdjacentHTML('beforeend',
        `<a href="${base}legal/software.html">${t('Licences et sources', 'Licenses & source')}</a><a href="${base}legal/sales-contract.html">${t('Projet de contrat de vente', 'Draft sales contract')}</a><a href="${base}legal/readiness.html">${t('Avant commercialisation', 'Before commercial launch')}</a>`);
    footer.querySelector('.footer-column:last-child a[href$="contact.html"]').innerHTML =
        t('Projet canadien', 'Canadian enquiries');
}

const translatedElements = [...document.querySelectorAll('[data-en]')];
translatedElements.forEach(element => { element.dataset.fr = element.innerHTML; });
const frenchTitle = document.title;
const description = document.querySelector('meta[name="description"]');
const frenchDescription = description ? description.content : '';

function applyLanguage(nextLanguage) {
    language = nextLanguage;
    document.documentElement.lang = language;
    translatedElements.forEach(element => {
        element.innerHTML = language === 'en' ? element.dataset.en : element.dataset.fr;
    });
    document.title = language === 'en' ? (document.body.dataset.titleEn || frenchTitle) : frenchTitle;
    if (description) description.content = language === 'en' ? (description.dataset.en || frenchDescription) : frenchDescription;
    document.querySelectorAll('a[href]').forEach(link => {
        const url = new URL(link.getAttribute('href'), location.href);
        if (url.origin !== location.origin || !url.pathname.endsWith('.html') || link.hasAttribute('download')) return;
        if (language === 'en') url.searchParams.set('lang', 'en');
        else url.searchParams.delete('lang');
        link.href = url.href;
    });
    const selector = document.querySelector('.language');
    if (selector) selector.value = language;
    document.querySelectorAll('[data-form-status]').forEach(status => { status.textContent = ''; });
}
applyLanguage(language);
document.querySelector('.language')?.addEventListener('change', event => {
    const nextLanguage = event.target.value;
    const url = new URL(location.href);
    if (nextLanguage === 'en') url.searchParams.set('lang', 'en');
    else url.searchParams.delete('lang');
    history.replaceState(null, '', url);
    applyLanguage(nextLanguage);
});

const menu = document.querySelector('.menu-toggle');
const nav = document.querySelector('.nav');
function closeMenu() {
    menu?.setAttribute('aria-expanded', 'false');
    nav?.classList.remove('is-open');
}
menu?.addEventListener('click', () => {
    const open = menu.getAttribute('aria-expanded') !== 'true';
    menu.setAttribute('aria-expanded', String(open));
    nav.classList.toggle('is-open', open);
});
nav?.addEventListener('click', event => {
    if (event.target.closest('a')) closeMenu();
});
document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu?.getAttribute('aria-expanded') === 'true') {
        closeMenu();
        menu.focus();
    }
});
document.querySelector('[data-print]')?.addEventListener('click', () => window.print());

const planSelect = document.querySelector('#buyer-plan');
const requestedPlan = new URLSearchParams(location.search).get('plan');
if (planSelect && [...planSelect.options].some(option => option.value === requestedPlan)) planSelect.value = requestedPlan;
const topicSelect = document.querySelector('#contact-topic');
const requestedTopic = new URLSearchParams(location.search).get('topic');
if (topicSelect) {
    const topic = requestedTopic === 'software' ? 'support' : requestedTopic;
    if ([...topicSelect.options].some(option => option.value === topic)) topicSelect.value = topic;
}
document.querySelectorAll('[data-mail-form]').forEach(form => {
    form.addEventListener('submit', event => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        const fields = new FormData(form);
        const lines = [...fields.entries()].filter(([name]) => name !== 'consent').map(([name, value]) => `${name}: ${String(value).trim()}`);
        const subject = `Aura_logiciel_inventoryversion1 — ${fields.get('plan') || fields.get('topic') || 'Contact'}`;
        const body = `Language: ${language}\n\n${lines.join('\n')}`;
        const href = `mailto:${commercialEmail}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
        const status = form.querySelector('[data-form-status]');
        status.textContent = language === 'fr'
            ? 'Ouverture de votre messagerie demandée. Rien n’a encore été envoyé. Si elle ne s’ouvre pas, utilisez le lien e-mail ci-dessous.'
            : 'Your email app has been requested. Nothing has been sent yet. If it does not open, use the email link below.';
        const fallback = form.querySelector('[data-mail-fallback]');
        fallback.href = href;
        fallback.hidden = false;
        location.href = href;
    });
    form.hidden = false;
});
