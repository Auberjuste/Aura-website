(() => {
const API_BASE = "http://127.0.0.1:8080";
const params = new URLSearchParams(window.location.search);
const sessionId = (params.get("session_id") || "").trim();

async function verifierEtRecupererCle(sid, tentative = 1) {
if (!sid) return;
const statusBox = document.querySelector("#claim-status") || document.body.appendChild(
Object.assign(document.createElement("p"), { id: "claim-status" })
);
statusBox.style.color = "#374151";
statusBox.textContent = "Vérification de votre paiement Stripe en cours...";

try {
const res = await fetch(`${API_BASE}/api/orders/claim?session_id=${encodeURIComponent(sid)}`);
const data = await res.json();

if (res.status === 404) {
if (tentative >= 10) {
statusBox.style.color = "#dc2626";
statusBox.textContent = "Délai dépassé. Cliquez sur le bouton pour réessayer ou contactez le support.";
return;
}
statusBox.textContent = `Confirmation Stripe en attente (tentative ${tentative}/10)...`;
setTimeout(() => verifierEtRecupererCle(sid, tentative + 1), 3000);
return;
}

if (!res.ok) {
statusBox.style.color = "#dc2626";
statusBox.textContent = data.error || "Impossible de récupérer la clé.";
return;
}

statusBox.style.color = "#059669";
statusBox.textContent = "";
const titre = document.createElement("strong");
titre.textContent = "Paiement confirmé ! Voici votre clé d'activation (copiez-la et conservez-la précieusement) : ";
const codeEl = document.createElement("code");
codeEl.textContent = data.key;
statusBox.append(titre, document.createElement("br"), codeEl);
} catch (err) {
statusBox.style.color = "#dc2626";
statusBox.textContent = "Erreur de connexion au serveur de licences.";
}
}

if (sessionId) {
verifierEtRecupererCle(sessionId);
}

document.querySelectorAll("button, a").forEach((el) => {
if (el.textContent && el.textContent.includes("Vérifier le paiement et récupérer la clé")) {
el.addEventListener("click", (e) => {
e.preventDefault();
const sid = sessionId || prompt("Entrez votre référence de session Stripe (cs_...) :");
if (sid) verifierEtRecupererCle(sid.trim());
});
}
});
})();

