import { api } from './api.js';
import { $, state } from './state.js';

function options(select, items, emptyLabel) {
    select.innerHTML = `<option value="">${emptyLabel}</option>`;
    for (const item of items) {
        const option = document.createElement('option');
        option.value = item.id;
        option.textContent = item.name;
        select.append(option);
    }
    select.value = items.some((item) => item.id === select.dataset.selected) ? select.dataset.selected : '';
}

export async function fetchGroups(networkId) {
    if (!networkId) return [];
    const response = await api(`/api/networks/${encodeURIComponent(networkId)}/groups`);
    return response.groups || [];
}

export async function loadGroups(networkId = state.networkId) {
    const select = $('#groupFilter');
    if (!select && !networkId) return [];
    if (select) select.disabled = !networkId;
    if (!networkId) {
        state.groups = [];
        if (select) options(select, [], 'Tất cả cụm');
        state.groupId = '';
        return [];
    }
    const groups = await fetchGroups(networkId);
    state.groups = groups;
    if (select) {
        select.dataset.selected = state.groupId;
        options(select, groups, 'Tất cả cụm');
        state.groupId = select.value;
    }
    return groups;
}

export async function loadWorkspaceFilters() {
    const select = $('#networkFilter');
    const query = new URLSearchParams(location.search);
    const projectHash = location.hash.startsWith('#projects/') ? decodeURIComponent(location.hash.slice('#projects/'.length)) : '';
    state.networkId ||= query.get('network_id') || projectHash || '';
    state.groupId ||= query.get('group_id') || '';
    const response = await api('/api/networks');
    const networks = response.networks || [];
    state.networks = networks;
    if (select) {
        select.dataset.selected = state.networkId;
        options(select, networks, 'Tất cả dự án');
        state.networkId = select.value;
    } else if (!state.networkId && networks[0]) {
        state.networkId = networks[0].id;
    }
    await loadGroups();
}

export function bindWorkspaceFilters(onChange) {
    const network = $('#networkFilter');
    const group = $('#groupFilter');
    network?.addEventListener('change', async (event) => {
        state.networkId = event.target.value;
        state.groupId = '';
        try {
            await loadGroups();
        } catch (error) {
            window.alert(`Không thể tải danh sách cụm: ${error.message}`);
        }
        state.page = 1;
        onChange();
    });
    group?.addEventListener('change', (event) => {
        state.groupId = event.target.value;
        state.page = 1;
        onChange();
    });

    $('#createNetwork')?.addEventListener('click', () => {
        $('#networkError').hidden = true;
        $('#networkName').value = '';
        $('#networkDialog').showModal();
        $('#networkName').focus();
    });
    $('#networkForm')?.addEventListener('submit', async (event) => {
        event.preventDefault();
        const button = $('#submitNetwork');
        const error = $('#networkError');
        button.disabled = true;
        error.hidden = true;
        try {
            const response = await api('/api/networks', {
                method: 'POST',
                body: JSON.stringify({name: $('#networkName').value.trim()}),
            });
            state.networkId = response.network.id;
            state.groupId = '';
            $('#networkDialog').close();
            await loadWorkspaceFilters();
            state.page = 1;
            onChange();
        } catch (cause) {
            error.textContent = cause.message;
            error.hidden = false;
        } finally {
            button.disabled = false;
        }
    });
}
