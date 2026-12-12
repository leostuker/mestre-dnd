const listaEl = document.getElementById("lista-campanhas");
const formEl = document.getElementById("form-nova-campanha");
const btnCriar = document.getElementById("btn-criar");
const btnPersonagemPrimeiro = document.getElementById("btn-personagem-primeiro");
const btnGerarIdeia = document.getElementById("btn-gerar-ideia");
const estiloEl = document.getElementById("estilo_mestre");

async function carregarCampanhas() {
	const resp = await fetch("/api/campanhas");
	const dados = await resp.json();
	const campanhas = dados.campanhas || [];

	if (campanhas.length === 0) {
		listaEl.innerHTML = '<p class="meta-texto">Nenhuma campanha criada ainda. Crie uma ao lado para abrir a Sessão Zero.</p>';
		return;
	}

	listaEl.innerHTML = "";
	for (const camp of campanhas) {
		const item = document.createElement("div");
		item.className = "item-campanha";

		const info = document.createElement("div");
		const titulo = document.createElement("h3");
		titulo.textContent = camp.titulo;

		const meta = document.createElement("div");
		meta.className = "meta-texto";
		const nomePers = camp.nome_personagem || "Sem personagem";
		const classeNivel = camp.classe && camp.classe !== "A definir" ? `${camp.classe} Nv ${camp.nivel}` : "Sessão Zero";
		meta.textContent = `${nomePers} (${classeNivel}) · Dia ${camp.dia_atual} · ${camp.modo_atual}`;

		info.appendChild(titulo);
		info.appendChild(meta);

		const acoes = document.createElement("div");
		acoes.className = "topo-acoes";

		const btnJogar = document.createElement("button");
		btnJogar.textContent = "Abrir Mesa";
		btnJogar.addEventListener("click", () => {
			window.location.href = `/mesa/${camp.id_campanha}`;
		});

		const btnExcluir = document.createElement("button");
		btnExcluir.className = "btn-perigo";
		btnExcluir.textContent = "Excluir";
		btnExcluir.addEventListener("click", async () => {
			if (!confirm(`Excluir a campanha "${camp.titulo}"?`)) {
				return;
			}
			await fetch(`/api/campanhas/${camp.id_campanha}`, { method: "DELETE" });
			carregarCampanhas();
		});

		acoes.appendChild(btnJogar);
		acoes.appendChild(btnExcluir);
		item.appendChild(info);
		item.appendChild(acoes);
		listaEl.appendChild(item);
	}
}

btnPersonagemPrimeiro.addEventListener("click", async () => {
	btnPersonagemPrimeiro.disabled = true;
	const resp = await fetch("/api/campanhas", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({
			estilo_mestre: estiloEl.value,
			modo_criacao: "personagem_primeiro",
		}),
	});
	btnPersonagemPrimeiro.disabled = false;

	if (!resp.ok) {
		alert("Erro ao iniciar sessão pelo personagem.");
		return;
	}
	const dados = await resp.json();
	window.location.href = `/mesa/${dados.id_campanha}`;
});

btnGerarIdeia.addEventListener("click", async () => {
	const textoOriginal = btnGerarIdeia.textContent;
	btnGerarIdeia.disabled = true;
	btnGerarIdeia.textContent = "Gerando...";

	const resp = await fetch("/api/campanhas/gerar-ideia", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({
			estilo_mestre: estiloEl.value,
			tema: document.getElementById("premissa").value,
		}),
	});

	btnGerarIdeia.disabled = false;
	btnGerarIdeia.textContent = textoOriginal;

	if (!resp.ok) {
		alert("Não foi possível gerar os dados da campanha.");
		return;
	}
	const dados = await resp.json();
	document.getElementById("titulo").value = dados.titulo || "";
	document.getElementById("premissa").value = dados.premissa || "";
	document.getElementById("notas_cenario").value = dados.notas_cenario || "";
});

formEl.addEventListener("submit", async (e) => {
	e.preventDefault();
	btnCriar.disabled = true;
	const payload = {
		titulo: document.getElementById("titulo").value,
		estilo_mestre: estiloEl.value,
		premissa: document.getElementById("premissa").value,
		notas_cenario: document.getElementById("notas_cenario").value,
		modo_criacao: "manual",
	};

	const resp = await fetch("/api/campanhas", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify(payload),
	});
	btnCriar.disabled = false;

	if (!resp.ok) {
		alert("Erro ao criar campanha.");
		return;
	}
	const dados = await resp.json();
	window.location.href = `/mesa/${dados.id_campanha}`;
});

carregarCampanhas();
