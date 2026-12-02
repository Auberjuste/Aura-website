'use strict';

(() => {
    const config = window.auraDistribution;
    const text = (fr, en) => document.documentElement.lang === 'en' ? en : fr;
    const status = document.querySelector('[data-distribution-status]');
    const show = (fr, en) => { if (status) status.textContent = text(fr, en); };
    const storageKey = 'aura-purchase-receipt';
    const checkout = document.querySelector('[data-checkout-form]');
    const englishCheckoutNotice = document.querySelector('[data-english-checkout-notice]');
    const receiptButton = document.querySelector('[data-receipt-button]');
    const keyOutput = document.querySelector('[data-activation-key]');
    let receipt;
    try {
        const stored = sessionStorage.getItem(storageKey);
        if (stored) receipt = JSON.parse(stored);
    } catch {
        show('Stockage de session inaccessible ou reçu invalide. Ne commencez pas de paiement dans ce navigateur.',
            'Session storage is unavailable or the receipt is invalid. Do not start payment in this browser.');
        if (checkout) checkout.inert = true;
    }

    async function post(path, value) {
        const response = await fetch(path, {
            method: 'POST', credentials: 'omit', redirect: 'error',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(value), signal: AbortSignal.timeout(30000)
        });
        if (!response.headers.get('Content-Type')?.includes('application/json')) {
            throw new Error(text('Service indisponible ou mal configuré. Contactez le support.',
                'Service unavailable or misconfigured. Contact support.'));
        }
        const data = await response.json();
        if (!response.ok) throw new Error(text(
            'Opération refusée ou service indisponible. Ne repayez pas ; contactez le support si vous avez été débité.',
            'Request refused or service unavailable. Do not pay again; contact support if you were charged.'));
        return data;
    }

    function updateCheckoutLanguage() {
        if (!checkout || !config?.checkoutEnabled) return;
        const english = document.documentElement.lang !== 'fr';
        checkout.hidden = english;
        if (englishCheckoutNotice) englishCheckoutNotice.hidden = !english;
    }

    if (checkout && config?.checkoutEnabled) {
        updateCheckoutLanguage();
        checkout.addEventListener('submit', async event => {
            event.preventDefault();
            if (!checkout.reportValidity()) return;
            if (receipt) {
                show('Un paiement a déjà été commencé dans cet onglet. Vérifiez son état ci-dessous avant tout nouvel achat.',
                    'A payment has already been started in this tab. Check its status below before buying again.');
                return;
            }
            const button = checkout.querySelector('button');
            button.disabled = true;
            try {
                // Confirm writable storage before creating a payable Checkout session.
                sessionStorage.setItem(storageKey, 'null');
                sessionStorage.removeItem(storageKey);
                const data = await post('/api/checkout', {
                    accept_terms: true,
                    language: document.documentElement.lang === 'en' ? 'en' : 'fr'
                });
                receipt = { order_id: data.order_id, receipt: data.receipt };
                sessionStorage.setItem(storageKey, JSON.stringify(receipt));
                const url = new URL(data.url);
                if (url.protocol !== 'https:' || url.hostname !== 'checkout.stripe.com') {
                    throw new Error(text('Adresse de paiement inattendue.', 'Unexpected checkout address.'));
                }
                location.assign(url.href);
            } catch (error) {
                show(`Paiement non ouvert : ${error.message}`, `Checkout not opened: ${error.message}`);
                button.disabled = false;
                if (receiptButton && receipt) receiptButton.hidden = false;
            }
        });
    }

    if (receiptButton && receipt) {
        receiptButton.hidden = false;
        receiptButton.addEventListener('click', async () => {
            receiptButton.disabled = true;
            keyOutput.value = '';
            keyOutput.parentElement.hidden = true;
            show('Vérification du paiement en cours…', 'Checking payment…');
            try {
                const data = await post('/api/receipt', receipt);
                if (data.state === 'pending') {
                    show('Confirmation du paiement en attente. Patientez puis vérifiez à nouveau ; ne repayez pas.',
                        'Payment confirmation is pending. Wait and check again; do not pay again.');
                } else if (data.state === 'paid' && /^AURA-[A-Za-z0-9_-]{43}$/.test(data.activation_key)) {
                    keyOutput.value = data.activation_key;
                    keyOutput.parentElement.hidden = false;
                    show('Conservez votre clé dans un endroit sûr. Saisissez-la dans Aura Logiciel pour activer ce poste.',
                        'Keep your key somewhere safe. Enter it in Aura Logiciel to activate this device.');
                } else {
                    throw new Error(text('Réponse de livraison invalide.', 'Invalid delivery response.'));
                }
            } catch (error) {
                show(`Vérification impossible : ${error.message}`, `Unable to check: ${error.message}`);
            } finally {
                receiptButton.disabled = false;
            }
        });
    }
    const cancelled = new URLSearchParams(location.search).get('payment') === 'cancel';
    if (cancelled && receipt) {
        show('Paiement interrompu. Vérifiez son état avant de recommencer. Pour une nouvelle tentative, contactez le support.',
            'Payment interrupted. Check its status before trying again. Contact support for a new attempt.');
    }

    const downloads = document.querySelector('[data-releases]');
    function renderReleases() {
        if (!downloads) return;
        downloads.replaceChildren();
        if (!Array.isArray(config?.releases)) {
            console.error('Aura Logiciel: missing or invalid public release configuration.');
            return;
        }
        for (const release of config.releases) {
            if (!release || typeof release.name !== 'string' || typeof release.version !== 'string'
                || !/^[a-f0-9]{64}$/i.test(release.sha256) || !Number.isSafeInteger(release.bytes)
                || release.bytes <= 0 || typeof release.url !== 'string') {
                console.error('Aura Logiciel: invalid release metadata; download not displayed.');
                continue;
            }
            let url;
            try {
                url = new URL(release.url, location.href);
            } catch (error) {
                console.error('Aura Logiciel: invalid release URL.', error);
                continue;
            }
            if (url.origin !== location.origin || !url.pathname.startsWith('/releases/')
                || url.search || url.hash) {
                console.error('Aura Logiciel: release URL must be a same-origin /releases/ file.');
                continue;
            }
            const article = document.createElement('article');
            article.className = 'card';
            const title = document.createElement('h3');
            title.textContent = `${release.name} · ${release.version}`;
            const size = document.createElement('p');
            size.textContent = `${(release.bytes / 1048576).toFixed(1)} MiB`;
            const link = document.createElement('a');
            link.className = 'button';
            link.href = url.href;
            link.download = '';
            link.textContent = text('Télécharger', 'Download');
            const hash = document.createElement('p');
            hash.className = 'release-hash';
            hash.textContent = `SHA-256 : ${release.sha256}`;
            article.append(title, size, link, hash);
            downloads.append(article);
        }
        document.querySelector('[data-no-releases]').hidden = downloads.childElementCount > 0;
    }
    renderReleases();
    document.querySelector('.language')?.addEventListener('change', () => {
        renderReleases();
        updateCheckoutLanguage();
        if (status) status.textContent = '';
    });
})();
