(() => {
            const apiUrlInput = document.querySelector('#api-url');
            const tokenInput = document.querySelector('#admin-token');
            const status = document.querySelector('#admin-status');

            function baseUrl() {
                return (apiUrlInput.value || 'http://127.0.0.1:8080').trim().replace(/\/+$/, '');
            }

            async function request(path, options = {}) {
                const token = tokenInput.value.trim();
                const response = await fetch(baseUrl() + path, {
                    ...options,
                    headers: {
                        ...options.headers,
                        Authorization: `Bearer ${token}`,
                        'Content-Type': 'application/json'
                    }
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.error || 'Opération refusée.');
                return data;
            }

            async function load() {
                if (!tokenInput.value.trim()) {
                    status.textContent = 'Veuillez saisir votre jeton administrateur.';
                    return;
                }
                status.textContent = 'Chargement...';
                try {
                    const data = await request('/api/admin/dashboard');

                    const statsEl = document.querySelector('#stats');
                    statsEl.hidden = false;
                    statsEl.innerHTML = Object.entries(data.totals).map(([name, value]) =>
                        `<article class="card"><strong>${value}</strong><p>${name}</p></article>`
                    ).join('');

                    document.querySelector('#create-box').hidden = false;
                    document.querySelector('#clients').hidden = false;

                    const rows = document.querySelector('#client-list');
                    rows.replaceChildren();

                    for (const client of data.clients) {
                        const row = document.createElement('tr');
                        const isActive = client.state === 'active';
                        const actions = isActive
                            ? `<button type="button" data-action="transfer">Transférer poste</button>
             <button type="button" data-action="revoke" style="color:#dc2626;">Révoquer</button>`
                            : '<em>Révoquée</em>';

                        const cells = [
                            client.order_reference || '-',
                            client.customer_email ? `${client.customer} (${client.customer_email})` : (client.customer || '-'),
                            isActive ? 'Actif' : 'Révoqué',
                            client.device ? `${client.device} (Tr: ${client.transfer_count})` : 'Non lié',
                            actions
                        ];

                        cells.forEach((value, index) => {
                            const cell = document.createElement('td');
                            if (index === 4) cell.innerHTML = value;
                            else cell.textContent = value;
                            row.append(cell);
                        });

                        row.querySelectorAll('[data-action]').forEach(button => {
                            button.addEventListener('click', async () => {
                                const action = button.dataset.action;
                                if (action === 'transfer') {
                                    if (!confirm('Libérer le poste actuel pour autoriser une activation sur un nouvel ordinateur ?')) return;
                                    try {
                                        await request(`/api/admin/licenses/${encodeURIComponent(client.id)}/transfer`, {
                                            method: 'POST',
                                            body: JSON.stringify({})
                                        });
                                        await load();
                                    } catch (error) {
                                        status.textContent = error.message;
                                    }
                                } else if (action === 'revoke') {
                                    const reason = prompt('Motif de révocation (ex. Remboursement, Fraude) :');
                                    if (reason === null) return;
                                    try {
                                        await request(`/api/admin/licenses/${encodeURIComponent(client.id)}/revoke`, {
                                            method: 'POST',
                                            body: JSON.stringify({ reason })
                                        });
                                        await load();
                                    } catch (error) {
                                        status.textContent = error.message;
                                    }
                                }
                            });
                        });

                        rows.append(row);
                    }
                    status.textContent = '';
                } catch (error) {
                    status.textContent = error.message;
                }
            }

            document.querySelector('#load-dashboard').addEventListener('click', load);

            document.querySelector('#create-license-btn').addEventListener('click', async () => {
                const customer = document.querySelector('#new-customer').value.trim();
                const customer_email = document.querySelector('#new-email').value.trim();
                const order_reference = document.querySelector('#new-order').value.trim();
                const resultEl = document.querySelector('#new-key-result');

                if (!customer) {
                    status.textContent = 'Le nom du client est obligatoire.';
                    return;
                }
                try {
                    const created = await request('/api/admin/licenses', {
                        method: 'POST',
                        body: JSON.stringify({ customer, customer_email, order_reference })
                    });
                    resultEl.textContent = `Clé générée (copiez-la maintenant) : ${created.key}`;
                    document.querySelector('#new-customer').value = '';
                    document.querySelector('#new-email').value = '';
                    document.querySelector('#new-order').value = '';
                    await load();
                } catch (error) {
                    status.textContent = error.message;
                }
            });
        })();
