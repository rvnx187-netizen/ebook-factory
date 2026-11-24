const form = document.querySelector('#client-form');
const message = document.querySelector('#message');
const clients = document.querySelector('#clients');
const search = document.querySelector('#search');
const cancel = document.querySelector('#cancel');

const escapeHtml = (value) => String(value ?? '').replace(/[&<>'"]/g, (char) => ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[char]));

async function loadClients() {
  const response = await fetch(`/api/clients?search=${encodeURIComponent(search.value)}`);
  const data = await response.json();
  clients.innerHTML = data.length ? data.map((client) => `
    <article class="client">
      <div><h3>${escapeHtml(client.name)}</h3><p>${escapeHtml(client.email)} · ${escapeHtml(client.phone)}</p><p>${escapeHtml(client.notes)}</p></div>
      <div class="client-actions"><button onclick="editClient(${client.id})">Editar</button> <button class="secondary" onclick="removeClient(${client.id})">Excluir</button></div>
    </article>`).join('') : '<p>Nenhum cliente encontrado.</p>';
}

function resetForm() {
  form.reset();
  document.querySelector('#client-id').value = '';
  document.querySelector('#form-title').textContent = 'Novo cliente';
  message.textContent = '';
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const id = document.querySelector('#client-id').value;
  const payload = Object.fromEntries(new FormData(form).entries());
  delete payload[''];
  const response = await fetch(id ? `/api/clients/${id}` : '/api/clients', { method: id ? 'PUT' : 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload) });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) { message.textContent = data.detail || 'Não foi possível salvar.'; return; }
  message.textContent = 'Cliente salvo.';
  resetForm();
  await loadClients();
});

window.editClient = async (id) => {
  const response = await fetch(`/api/clients/${id}`);
  const client = await response.json();
  document.querySelector('#client-id').value = client.id;
  for (const field of ['name', 'email', 'phone', 'notes']) document.querySelector(`#${field}`).value = client[field] || '';
  document.querySelector('#form-title').textContent = 'Editar cliente';
  window.scrollTo({top: 0, behavior: 'smooth'});
};

window.removeClient = async (id) => {
  if (!window.confirm('Excluir este cliente?')) return;
  const response = await fetch(`/api/clients/${id}`, {method: 'DELETE'});
  if (response.ok) await loadClients();
};

cancel.addEventListener('click', resetForm);
search.addEventListener('input', loadClients);
loadClients();
