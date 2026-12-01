// Monta o e-mail em runtime para não deixá-lo legível no HTML para robôs de spam.
document.querySelectorAll("a.email").forEach((a) => {
    const address = `${a.dataset.user}@${a.dataset.domain}`;
    a.href = `mailto:${address}`;
    a.textContent = address;
});
