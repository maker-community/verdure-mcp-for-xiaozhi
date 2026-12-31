const dialog = document.getElementById('donate');
const image = document.getElementById('qr-image');
const options = [...dialog.querySelectorAll('[data-src]')];

function selectPayment(selected) {
    for (const button of options) {
        button.setAttribute('aria-pressed', String(button === selected));
    }
    image.alt = selected.textContent;
    image.src = selected.dataset.src;
}

document.getElementById('show-qr').addEventListener('click', () => {
    selectPayment(options[0]);
    dialog.showModal();
});
for (const button of options) button.addEventListener('click', () => selectPayment(button));
dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const box = dialog.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom) dialog.close();
});
document.getElementById('share').addEventListener('click', async event => {
    const url = new URL('/', location.origin).href;
    const button = event.currentTarget;
    try {
        await navigator.clipboard.writeText(url);
        document.getElementById('share-status').textContent = button.dataset.copied;
    } catch {
        const field = document.getElementById('share-url');
        field.value = url;
        field.hidden = false;
        field.select();
    }
});
