const listaEl = document.getElementById("lista-campanhas");
const formEl = document.getElementById("form-nova-campanha");
const btnCriar = document.getElementById("btn-criar");
const btnPersonagemPrimeiro = document.getElementById("btn-personagem-primeiro");
const btnGerarIdeia = document.getElementById("btn-gerar-ideia");
const estiloEl = document.getElementById("estilo_mestre");
const erroLobbyEl = document.getElementById("erro-lobby");

const controladorEventos = new AbortController();

window.addEventListener("pagehide", () => controladorEventos.abort(), { once: true });

function mostrarErroLobby(mensagem) {
	if (!erroLobbyEl) {
		return;
	}
	erroLobbyEl.textContent = mensagem;
	erroLobbyEl.classList.remove("oculto");
}

function limparErroLobby() {
	if (!erroLobbyEl) {
		return;
	}
	erroLobbyEl.textContent = "";
	erroLobbyEl.classList.add("oculto");
}

async function carregarCampanhas() {
	limparErroLobby();
	try {
		const resp = await fetch("/api/campanhas");
		if (!resp.ok) {
			throw new Error("Falha ao carregar campanhas.");
		}
		const dados = await resp.json();
		const campanhas = dados.campanhas || [];

		if (campanhas.length === 0) {
			listaEl.innerHTML = "";
			const p = document.createElement("p");
			p.className = "meta-texto";
			p.textContent = "Nenhuma campanha criada ainda. Crie uma ao lado para abrir a Sessão Zero.";
			listaEl.appendChild(p);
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
			btnJogar.type = "button";
			btnJogar.textContent = "Abrir Mesa";
			btnJogar.dataset.acao = "abrir";
			btnJogar.dataset.id = String(camp.id_campanha);

			const btnExcluir = document.createElement("button");
			btnExcluir.type = "button";
			btnExcluir.className = "btn-perigo";
			btnExcluir.textContent = "Excluir";
			btnExcluir.dataset.acao = "excluir";
			btnExcluir.dataset.id = String(camp.id_campanha);
			btnExcluir.dataset.titulo = camp.titulo;

			acoes.appendChild(btnJogar);
			acoes.appendChild(btnExcluir);
			item.appendChild(info);
			item.appendChild(acoes);
			listaEl.appendChild(item);
		}
	} catch (erro) {
		listaEl.innerHTML = "";
		const p = document.createElement("p");
		p.className = "meta-texto";
		p.textContent = "Não foi possível carregar as campanhas.";
		listaEl.appendChild(p);
		mostrarErroLobby("Não foi possível carregar a lista de campanhas.");
	}
}

listaEl.addEventListener("click", async (e) => {
	const botao = e.target.closest("button[data-acao]");
	if (!botao) {
		return;
	}
	const acao = botao.dataset.acao;
	const idCampanha = botao.dataset.id;
	if (!idCampanha) {
		return;
	}

	if (acao === "abrir") {
		window.location.href = `/mesa/${idCampanha}`;
		return;
	}

	if (acao === "excluir") {
		const tituloCampanha = botao.dataset.titulo || "";
		if (!confirm(`Excluir a campanha "${tituloCampanha}"?`)) {
			return;
		}
		limparErroLobby();
		botao.disabled = true;
		try {
			const resp = await fetch(`/api/campanhas/${idCampanha}`, { method: "DELETE" });
			if (!resp.ok) {
				throw new Error("Erro ao excluir campanha.");
			}
			await carregarCampanhas();
		} catch (erro) {
			botao.disabled = false;
			mostrarErroLobby("Erro ao excluir a campanha.");
		}
	}
}, { signal: controladorEventos.signal });

btnPersonagemPrimeiro.addEventListener("click", async () => {
	limparErroLobby();
	btnPersonagemPrimeiro.disabled = true;
	try {
		const resp = await fetch("/api/campanhas", {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({
				estilo_mestre: estiloEl.value,
				modo_criacao: "personagem_primeiro",
			}),
		});
		if (!resp.ok) {
			mostrarErroLobby("Erro ao iniciar sessão pelo personagem.");
			return;
		}
		const dados = await resp.json();
		window.location.href = `/mesa/${dados.id_campanha}`;
	} catch (erro) {
		mostrarErroLobby("Falha de conexão ao iniciar sessão pelo personagem.");
	} finally {
		btnPersonagemPrimeiro.disabled = false;
	}
}, { signal: controladorEventos.signal });

btnGerarIdeia.addEventListener("click", async () => {
	limparErroLobby();
	const textoOriginal = btnGerarIdeia.textContent;
	btnGerarIdeia.disabled = true;
	btnGerarIdeia.textContent = "Gerando...";

	try {
		const resp = await fetch("/api/campanhas/gerar-ideia", {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({
				estilo_mestre: estiloEl.value,
				tema: document.getElementById("premissa").value,
			}),
		});
		if (!resp.ok) {
			mostrarErroLobby("Não foi possível gerar os dados da campanha.");
			return;
		}
		const dados = await resp.json();
		document.getElementById("titulo").value = dados.titulo || "";
		document.getElementById("premissa").value = dados.premissa || "";
		document.getElementById("notas_cenario").value = dados.notas_cenario || "";
	} catch (erro) {
		mostrarErroLobby("Falha de conexão ao gerar ideia com IA.");
	} finally {
		btnGerarIdeia.disabled = false;
		btnGerarIdeia.textContent = textoOriginal;
	}
}, { signal: controladorEventos.signal });

formEl.addEventListener("submit", async (e) => {
	e.preventDefault();
	limparErroLobby();
	btnCriar.disabled = true;
	const payload = {
		titulo: document.getElementById("titulo").value,
		estilo_mestre: estiloEl.value,
		premissa: document.getElementById("premissa").value,
		notas_cenario: document.getElementById("notas_cenario").value,
		modo_criacao: "manual",
	};

	try {
		const resp = await fetch("/api/campanhas", {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify(payload),
		});
		if (!resp.ok) {
			mostrarErroLobby("Erro ao criar campanha.");
			return;
		}
		const dados = await resp.json();
		window.location.href = `/mesa/${dados.id_campanha}`;
	} catch (erro) {
		mostrarErroLobby("Falha de conexão ao criar campanha.");
	} finally {
		btnCriar.disabled = false;
	}
}, { signal: controladorEventos.signal });

carregarCampanhas();
