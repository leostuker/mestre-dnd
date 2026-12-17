const partesUrl = window.location.pathname.split("/").filter(Boolean);
const ID_CAMPANHA = partesUrl[partesUrl.length - 1];

let estadoAtual = null;
let abaFichaAtiva = "pericias";
let abaCodexAtiva = "missao";
let gridRecolhido = false;
let enviandoTurno = false;
let narracaoAuto = localStorage.getItem("mestre_dnd_narrar_auto") === "true";
let audioAtual = null;
let gravadorMidia = null;
let streamMicrofone = null;
let chunksAudio = [];
let gravandoAudio = false;
let elementoFocoAnterior = null;

const controladorEventos = new AbortController();
const urlsBlobAtivas = new Set();

window.addEventListener("pagehide", () => {
	controladorEventos.abort();
	for (const url of urlsBlobAtivas) {
		URL.revokeObjectURL(url);
	}
	urlsBlobAtivas.clear();
}, { once: true });

const chatEl = document.getElementById("chat-mensagens");
const indicadorEl = document.getElementById("indicador-ferramenta");
const campoAcao = document.getElementById("campo-acao");
const btnEnviar = document.getElementById("btn-enviar");
const btnToggleNarracao = document.getElementById("btn-toggle-narracao");
const btnPararAudio = document.getElementById("btn-parar-audio");
const btnGravarAudio = document.getElementById("btn-gravar-audio");
const btnVoltarTurno = document.getElementById("btn-voltar-turno");
const tabuleiroGridEl = document.getElementById("tabuleiro-grid");
const erroMesaEl = document.getElementById("erro-mesa");
const erroEditarEl = document.getElementById("erro-editar-ficha");
const erroRolarEl = document.getElementById("erro-rolar");

function mostrarErroElemento(el, mensagem) {
	if (!el) {
		return;
	}
	el.textContent = mensagem;
	el.classList.remove("oculto");
}

function limparErroElemento(el) {
	if (!el) {
		return;
	}
	el.textContent = "";
	el.classList.add("oculto");
}

function abrirModal(modal, focoInicial) {
	if (!modal) {
		return;
	}
	elementoFocoAnterior = document.activeElement instanceof HTMLElement ? document.activeElement : null;
	modal.classList.remove("oculto");
	if (focoInicial) {
		focoInicial.focus();
	}
}

function fecharModal(modal) {
	if (!modal) {
		return;
	}
	modal.classList.add("oculto");
	if (elementoFocoAnterior && typeof elementoFocoAnterior.focus === "function") {
		elementoFocoAnterior.focus();
	}
	elementoFocoAnterior = null;
}

function atualizarBotaoNarracao() {
	btnToggleNarracao.textContent = narracaoAuto ? "Narrar: ON" : "Narrar: OFF";
	btnToggleNarracao.classList.toggle("btn-toggle-ativo", narracaoAuto);
}

function formatarTempoAudio(segundos) {
	if (!Number.isFinite(segundos) || segundos < 0) {
		return "0:00";
	}
	const total = Math.floor(segundos);
	const min = Math.floor(total / 60);
	const seg = total % 60;
	return `${min}:${seg < 10 ? "0" : ""}${seg}`;
}

function pararAudioAtual() {
	if (audioAtual) {
		audioAtual.pause();
		audioAtual.currentTime = 0;
		audioAtual = null;
	}
	btnPararAudio.classList.add("oculto");
}

const VELOCIDADES_AUDIO = [1, 1.25, 1.5, 2, 0.75];
const ICONE_PLAY = '<svg width="11" height="11" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true"><polygon points="2,1 11,6 2,11"/></svg>';
const ICONE_PAUSE = '<svg width="11" height="11" viewBox="0 0 12 12" fill="currentColor" aria-hidden="true"><rect x="2" y="1" width="3" height="10"/><rect x="7" y="1" width="3" height="10"/></svg>';

function obterVelocidadeSalva() {
	const salva = Number(localStorage.getItem("mestre_dnd_velocidade_audio"));
	return VELOCIDADES_AUDIO.includes(salva) ? salva : 1;
}

function criarPlayerAudioMensagem(obterTexto) {
	const rodape = document.createElement("div");
	rodape.className = "msg-audio-rodape";

	const btnOuvir = document.createElement("button");
	btnOuvir.type = "button";
	btnOuvir.className = "btn-ouvir";
	btnOuvir.textContent = "Ouvir";
	rodape.appendChild(btnOuvir);

	const playerBox = document.createElement("div");
	playerBox.className = "player-audio oculto";

	const btnPlayPause = document.createElement("button");
	btnPlayPause.type = "button";
	btnPlayPause.className = "btn-player-ctrl btn-player-icone";
	btnPlayPause.innerHTML = ICONE_PLAY;
	btnPlayPause.title = "Reproduzir";
	btnPlayPause.setAttribute("aria-label", "Reproduzir");

	const btnVoltar = document.createElement("button");
	btnVoltar.type = "button";
	btnVoltar.className = "btn-player-ctrl";
	btnVoltar.textContent = "-5s";
	btnVoltar.title = "Voltar 5 segundos";

	const btnVelocidade = document.createElement("button");
	btnVelocidade.type = "button";
	btnVelocidade.className = "btn-player-ctrl";
	let velocidadeAtual = obterVelocidadeSalva();
	btnVelocidade.textContent = `${velocidadeAtual}x`;
	btnVelocidade.title = "Velocidade de reprodução";

	const progresso = document.createElement("input");
	progresso.type = "range";
	progresso.className = "player-audio-progresso";
	progresso.min = "0";
	progresso.max = "100";
	progresso.value = "0";
	progresso.step = "0.1";
	progresso.setAttribute("aria-label", "Progresso da narração");

	const tempoEl = document.createElement("span");
	tempoEl.className = "player-audio-tempo";
	tempoEl.textContent = "0:00 / 0:00";

	playerBox.appendChild(btnPlayPause);
	playerBox.appendChild(btnVoltar);
	playerBox.appendChild(btnVelocidade);
	playerBox.appendChild(progresso);
	playerBox.appendChild(tempoEl);
	rodape.appendChild(playerBox);

	const cacheAudio = { texto: "", url: null };
	let playerLocal = null;

	function definirEstadoPlay(tocando) {
		btnPlayPause.innerHTML = tocando ? ICONE_PAUSE : ICONE_PLAY;
		const rotulo = tocando ? "Pausar" : "Reproduzir";
		btnPlayPause.title = rotulo;
		btnPlayPause.setAttribute("aria-label", rotulo);
	}

	function atualizarTempoUI() {
		if (!playerLocal) {
			return;
		}
		const duracao = Number.isFinite(playerLocal.duration) ? playerLocal.duration : 0;
		const atual = Number.isFinite(playerLocal.currentTime) ? playerLocal.currentTime : 0;
		progresso.value = duracao > 0 ? String((atual / duracao) * 100) : "0";
		tempoEl.textContent = `${formatarTempoAudio(atual)} / ${formatarTempoAudio(duracao)}`;
	}

	async function iniciar() {
		const textoLimpo = (obterTexto() || "").trim();
		if (!textoLimpo) {
			return;
		}
		if (playerLocal && cacheAudio.texto === textoLimpo) {
			if (audioAtual && audioAtual !== playerLocal) {
				audioAtual.pause();
			}
			audioAtual = playerLocal;
			try {
				await playerLocal.play();
			} catch (erro) {
				mostrarErroElemento(erroMesaEl, "Não foi possível reproduzir o áudio.");
			}
			return;
		}

		btnOuvir.textContent = "Gerando...";
		btnOuvir.disabled = true;

		try {
			const resp = await fetch("/api/audio/narrar", {
				method: "POST",
				headers: { "Content-Type": "application/json" },
				body: JSON.stringify({ texto: textoLimpo }),
			});
			if (!resp.ok) {
				throw new Error("Falha ao gerar áudio.");
			}
			const blob = await resp.blob();
			if (cacheAudio.url) {
				URL.revokeObjectURL(cacheAudio.url);
				urlsBlobAtivas.delete(cacheAudio.url);
			}
			cacheAudio.url = URL.createObjectURL(blob);
			urlsBlobAtivas.add(cacheAudio.url);
			cacheAudio.texto = textoLimpo;

			if (playerLocal) {
				playerLocal.pause();
			}
			playerLocal = new Audio(cacheAudio.url);
			playerLocal.playbackRate = velocidadeAtual;

			playerLocal.addEventListener("loadedmetadata", atualizarTempoUI, { signal: controladorEventos.signal });
			playerLocal.addEventListener("timeupdate", atualizarTempoUI, { signal: controladorEventos.signal });
			playerLocal.addEventListener("play", () => {
				if (audioAtual && audioAtual !== playerLocal) {
					audioAtual.pause();
				}
				audioAtual = playerLocal;
				definirEstadoPlay(true);
				btnPararAudio.classList.remove("oculto");
			}, { signal: controladorEventos.signal });
			playerLocal.addEventListener("pause", () => {
				definirEstadoPlay(false);
				if (audioAtual === playerLocal) {
					btnPararAudio.classList.add("oculto");
				}
			}, { signal: controladorEventos.signal });
			playerLocal.addEventListener("ended", () => {
				definirEstadoPlay(false);
				playerLocal.currentTime = 0;
				atualizarTempoUI();
				if (audioAtual === playerLocal) {
					audioAtual = null;
					btnPararAudio.classList.add("oculto");
				}
			}, { signal: controladorEventos.signal });
			playerLocal.addEventListener("error", () => {
				definirEstadoPlay(false);
				if (audioAtual === playerLocal) {
					audioAtual = null;
					btnPararAudio.classList.add("oculto");
				}
			}, { signal: controladorEventos.signal });

			btnOuvir.classList.add("oculto");
			playerBox.classList.remove("oculto");
			await playerLocal.play();
		} catch (erro) {
			btnOuvir.textContent = "Ouvir";
			btnOuvir.disabled = false;
			mostrarErroElemento(erroMesaEl, "Não foi possível gerar ou reproduzir a narração.");
		}
	}

	btnOuvir.addEventListener("click", iniciar, { signal: controladorEventos.signal });

	btnPlayPause.addEventListener("click", async () => {
		if (!playerLocal) {
			await iniciar();
			return;
		}
		if (playerLocal.paused) {
			if (audioAtual && audioAtual !== playerLocal) {
				audioAtual.pause();
			}
			audioAtual = playerLocal;
			try {
				await playerLocal.play();
			} catch (erro) {
				mostrarErroElemento(erroMesaEl, "Não foi possível reproduzir o áudio.");
			}
		} else {
			playerLocal.pause();
		}
	}, { signal: controladorEventos.signal });

	btnVoltar.addEventListener("click", () => {
		if (!playerLocal) {
			return;
		}
		playerLocal.currentTime = Math.max(0, playerLocal.currentTime - 5);
		atualizarTempoUI();
	}, { signal: controladorEventos.signal });

	btnVelocidade.addEventListener("click", () => {
		const indice = VELOCIDADES_AUDIO.indexOf(velocidadeAtual);
		velocidadeAtual = VELOCIDADES_AUDIO[(indice + 1) % VELOCIDADES_AUDIO.length];
		btnVelocidade.textContent = `${velocidadeAtual}x`;
		localStorage.setItem("mestre_dnd_velocidade_audio", String(velocidadeAtual));
		if (playerLocal) {
			playerLocal.playbackRate = velocidadeAtual;
		}
	}, { signal: controladorEventos.signal });

	progresso.addEventListener("input", () => {
		if (!playerLocal || !Number.isFinite(playerLocal.duration) || playerLocal.duration <= 0) {
			return;
		}
		playerLocal.currentTime = (Number(progresso.value) / 100) * playerLocal.duration;
		atualizarTempoUI();
	}, { signal: controladorEventos.signal });

	return { rodape, iniciar };
}

function escaparHtml(texto) {
	return String(texto || "")
		.replace(/&/g, "&amp;")
		.replace(/</g, "&lt;")
		.replace(/>/g, "&gt;")
		.replace(/"/g, "&quot;")
		.replace(/'/g, "&#39;");
}

function formatarInlineMarkdown(textoEscapado) {
	return textoEscapado
		.replace(/`([^`]+)`/g, "<code>$1</code>")
		.replace(/\*\*\*([^*]+)\*\*\*/g, "<strong><em>$1</em></strong>")
		.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
		.replace(/__([^_]+)__/g, "<strong>$1</strong>")
		.replace(/\*([^*\n]+)\*/g, "<em>$1</em>")
		.replace(/(^|[\s(])_([^_\n]+)_(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>")
		.replace(/~~([^~]+)~~/g, "<del>$1</del>");
}

function renderizarMarkdownSeguro(texto) {
	const linhas = escaparHtml(texto).replace(/\r\n/g, "\n").split("\n");
	const saida = [];
	let paragrafo = [];
	let listaTipo = null;
	let listaItens = [];
	let citacao = [];

	function fecharParagrafo() {
		if (paragrafo.length) {
			saida.push(`<p>${paragrafo.map(formatarInlineMarkdown).join("<br>")}</p>`);
			paragrafo = [];
		}
	}

	function fecharLista() {
		if (listaTipo) {
			const itensHtml = listaItens.map((item) => `<li>${formatarInlineMarkdown(item)}</li>`).join("");
			saida.push(`<${listaTipo}>${itensHtml}</${listaTipo}>`);
			listaTipo = null;
			listaItens = [];
		}
	}

	function fecharCitacao() {
		if (citacao.length) {
			saida.push(`<blockquote>${citacao.map(formatarInlineMarkdown).join("<br>")}</blockquote>`);
			citacao = [];
		}
	}

	for (const linha of linhas) {
		const limpa = linha.trim();
		if (!limpa) {
			fecharParagrafo();
			fecharLista();
			fecharCitacao();
			continue;
		}

		const mTitulo = limpa.match(/^(#{1,4})\s+(.+)$/);
		if (mTitulo) {
			fecharParagrafo();
			fecharLista();
			fecharCitacao();
			const tag = mTitulo[1].length >= 4 ? "h4" : "h3";
			saida.push(`<${tag}>${formatarInlineMarkdown(mTitulo[2])}</${tag}>`);
			continue;
		}

		if (/^(-{3,}|\*{3,})$/.test(limpa)) {
			fecharParagrafo();
			fecharLista();
			fecharCitacao();
			saida.push("<hr>");
			continue;
		}

		const mCitacao = limpa.match(/^&gt;\s?(.*)$/);
		if (mCitacao) {
			fecharParagrafo();
			fecharLista();
			citacao.push(mCitacao[1]);
			continue;
		}
		fecharCitacao();

		const mUl = limpa.match(/^[-*]\s+(.+)$/);
		if (mUl) {
			fecharParagrafo();
			if (listaTipo && listaTipo !== "ul") {
				fecharLista();
			}
			listaTipo = "ul";
			listaItens.push(mUl[1]);
			continue;
		}

		const mOl = limpa.match(/^\d+\.\s+(.+)$/);
		if (mOl) {
			fecharParagrafo();
			if (listaTipo && listaTipo !== "ol") {
				fecharLista();
			}
			listaTipo = "ol";
			listaItens.push(mOl[1]);
			continue;
		}

		fecharLista();
		paragrafo.push(linha);
	}

	fecharParagrafo();
	fecharLista();
	fecharCitacao();
	return saida.join("");
}

function formatarMod(mod) {
	return mod >= 0 ? `+${mod}` : `${mod}`;
}

function criarBadgeRolagem(badge) {
	const el = document.createElement("div");
	let classeExtra = "";
	if (badge.critico) {
		classeExtra = " critico";
	} else if (badge.sucesso === true) {
		classeExtra = " sucesso";
	} else if (badge.sucesso === false) {
		classeExtra = " falha";
	}
	el.className = `badge-rolagem${classeExtra}`;
	el.textContent = `${badge.titulo}: ${badge.detalhes}`;
	return el;
}

function atualizarBotaoVoltar() {
	if (!btnVoltarTurno) {
		return;
	}
	const temMensagemJogador = Boolean(chatEl && chatEl.querySelector(".msg-jogador"));
	btnVoltarTurno.disabled = enviandoTurno || !temMensagemJogador;
}

function criarElementoMensagem(papel, conteudo, rolagens = [], idMensagem = null) {
	const box = document.createElement("div");
	box.className = `msg msg-${papel}`;

	const topo = document.createElement("div");
	topo.className = "msg-topo";

	const autor = document.createElement("div");
	autor.className = "msg-autor";
	autor.textContent = papel === "jogador" ? "Você" : (papel === "mestre" ? "Mestre" : "Sistema");
	topo.appendChild(autor);

	let idAtual = idMensagem;
	let btnVoltarMsg = null;
	if (papel === "jogador") {
		btnVoltarMsg = document.createElement("button");
		btnVoltarMsg.type = "button";
		btnVoltarMsg.className = "btn-voltar-msg";
		btnVoltarMsg.textContent = "Voltar";
		btnVoltarMsg.title = "Desfazer esta mensagem e tudo que veio depois";
		if (idAtual == null) {
			btnVoltarMsg.classList.add("oculto");
		}
		btnVoltarMsg.addEventListener("click", () => {
			if (idAtual != null) {
				voltarTurno(idAtual, textoBruto);
			}
		}, { signal: controladorEventos.signal });
		topo.appendChild(btnVoltarMsg);
	}

	box.appendChild(topo);

	const rolagensBox = document.createElement("div");
	rolagensBox.className = "rolagens-box";
	if (!rolagens || rolagens.length === 0) {
		rolagensBox.classList.add("oculto");
	} else {
		for (const r of rolagens) {
			rolagensBox.appendChild(criarBadgeRolagem(r));
		}
	}
	box.appendChild(rolagensBox);

	const corpo = document.createElement("div");
	corpo.className = "msg-corpo";
	let textoBruto = conteudo || "";

	function atualizarConteudo(novoTexto) {
		textoBruto = novoTexto || "";
		if (papel === "mestre") {
			corpo.innerHTML = renderizarMarkdownSeguro(textoBruto);
		} else {
			corpo.textContent = textoBruto;
		}
	}

	function mostrarErroInline(mensagem) {
		let erroInline = box.querySelector(".msg-erro-inline");
		if (!erroInline) {
			erroInline = document.createElement("div");
			erroInline.className = "msg-erro-inline";
			erroInline.setAttribute("role", "alert");
			if (controleAudio) {
				box.insertBefore(erroInline, controleAudio.rodape);
			} else {
				box.appendChild(erroInline);
			}
		}
		erroInline.textContent = mensagem;
		rolarChatParaFim();
	}

	function definirIdMensagem(novoId) {
		idAtual = novoId;
		if (btnVoltarMsg && novoId != null) {
			btnVoltarMsg.classList.remove("oculto");
		}
	}

	atualizarConteudo(textoBruto);
	box.appendChild(corpo);

	let controleAudio = null;
	if (papel === "mestre") {
		controleAudio = criarPlayerAudioMensagem(() => textoBruto);
		box.appendChild(controleAudio.rodape);
	}

	return {
		box,
		rolagensBox,
		corpo,
		iniciarAudio: controleAudio ? controleAudio.iniciar : null,
		atualizarConteudo,
		mostrarErroInline,
		definirIdMensagem,
		obterTexto: () => textoBruto,
	};
}

function rolarChatParaFim() {
	chatEl.scrollTop = chatEl.scrollHeight;
}

function renderizarFicha() {
	if (!estadoAtual) {
		return;
	}
	const camp = estadoAtual.campanha;
	const pers = estadoAtual.personagem;

	document.getElementById("titulo-campanha").textContent = camp.titulo;
	document.getElementById("badge-modo").textContent = camp.modo_atual.replace("_", " ").toUpperCase();
	document.getElementById("pers-nome").textContent = pers.nome;
	const sub = pers.classe !== "A definir" ? `${pers.especie} · ${pers.classe} Nv ${pers.nivel}` : "Em criação (Sessão Zero)";
	document.getElementById("pers-subtitulo").textContent = sub;

	const pctPv = Math.max(0, Math.min(100, Math.round((pers.pv_atual / Math.max(1, pers.pv_maximo)) * 100)));
	const txtTemp = pers.pv_temporario > 0 ? ` (+${pers.pv_temporario})` : "";
	document.getElementById("pers-pv-texto").textContent = `${pers.pv_atual} / ${pers.pv_maximo}${txtTemp}`;
	document.getElementById("pers-pv-barra").style.width = `${pctPv}%`;

	document.getElementById("pers-ca").textContent = pers.ca;
	document.getElementById("pers-desloc").textContent = `${pers.deslocamento_m}m`;
	document.getElementById("pers-prof").textContent = formatarMod(pers.bonus_proficiencia);

	const tagsEl = document.getElementById("pers-tags");
	tagsEl.innerHTML = "";
	if (pers.inspiracao_heroica) {
		const tag = document.createElement("span");
		tag.className = "tag-inspiracao";
		tag.textContent = "Inspiração Heroica";
		tagsEl.appendChild(tag);
	}
	if (pers.nivel_exaustao > 0) {
		const tag = document.createElement("span");
		tag.className = "tag-condicao";
		tag.textContent = `Exaustão ${pers.nivel_exaustao} (${pers.exaustao_detalhes.penalidade_d20} d20)`;
		tagsEl.appendChild(tag);
	}
	if (pers.concentracao_magia) {
		const tag = document.createElement("span");
		tag.className = "tag-inspiracao";
		tag.textContent = `Conc.: ${pers.concentracao_magia}`;
		tagsEl.appendChild(tag);
	}
	for (const cond of pers.condicoes || []) {
		const tag = document.createElement("span");
		tag.className = "tag-condicao";
		tag.textContent = cond;
		tagsEl.appendChild(tag);
	}

	const atribEl = document.getElementById("pers-atributos");
	atribEl.innerHTML = "";
	const mapaAtribs = [
		["FOR", "forca", "for"],
		["DES", "destreza", "des"],
		["CON", "constituicao", "con"],
		["INT", "inteligencia", "int"],
		["SAB", "sabedoria", "sab"],
		["CAR", "carisma", "car"],
	];
	for (const [sigla, campo, chaveMod] of mapaAtribs) {
		const box = document.createElement("div");
		box.className = "caixa-atributo";

		const siglaEl = document.createElement("div");
		siglaEl.className = "sigla";
		siglaEl.textContent = sigla;

		const modEl = document.createElement("div");
		modEl.className = "mod";
		modEl.textContent = formatarMod(pers.modificadores[chaveMod]);

		const brutoEl = document.createElement("div");
		brutoEl.className = "bruto";
		brutoEl.textContent = String(pers[campo]);

		box.appendChild(siglaEl);
		box.appendChild(modEl);
		box.appendChild(brutoEl);
		atribEl.appendChild(box);
	}

	renderizarConteudoAbaFicha();
}

function renderizarConteudoAbaFicha() {
	const container = document.getElementById("conteudo-aba-ficha");
	const pers = estadoAtual.personagem;
	container.innerHTML = "";

	const ul = document.createElement("ul");
	ul.className = "lista-simples";

	if (abaFichaAtiva === "pericias") {
		const profs = (pers.pericias && pers.pericias.proficientes) || [];
		const specs = (pers.pericias && pers.pericias.especializacao) || [];
		const salvs = pers.salvaguardas || [];
		const itens = [
			`Salvaguardas: ${salvs.length ? salvs.join(", ") : "Nenhuma"}`,
			`Proficientes: ${profs.length ? profs.join(", ") : "Nenhuma"}`,
			`Especialização: ${specs.length ? specs.join(", ") : "Nenhuma"}`,
			`Dados de Vida: ${pers.dados_vida_disponiveis}/${pers.nivel} (${pers.dado_vida})`,
			`Idiomas: ${(pers.idiomas || []).join(", ")}`,
		];
		for (const t of itens) {
			const li = document.createElement("li");
			li.textContent = t;
			ul.appendChild(li);
		}
	} else if (abaFichaAtiva === "magias") {
		if (pers.cd_magia > 0) {
			const liCd = document.createElement("li");
			liCd.textContent = `CD de Magia: ${pers.cd_magia} (${pers.atributo_conjuracao})`;
			ul.appendChild(liCd);
		}
		const maximos = (pers.espacos_magia && pers.espacos_magia.maximos) || {};
		const gastos = (pers.espacos_magia && pers.espacos_magia.gastos) || {};
		for (const circ of Object.keys(maximos)) {
			const liEsp = document.createElement("li");
			const disp = Math.max(0, maximos[circ] - (gastos[circ] || 0));
			liEsp.textContent = `Espaços ${circ}º círculo: ${disp}/${maximos[circ]}`;
			ul.appendChild(liEsp);
		}
		for (const mag of pers.magias || []) {
			const liMag = document.createElement("li");
			liMag.textContent = `${mag.nome} (${mag.circulo === 0 ? "Truque" : `${mag.circulo}º`})${mag.concentracao ? " [C]" : ""}`;
			ul.appendChild(liMag);
		}
		if (!ul.children.length) {
			const liVazio = document.createElement("li");
			liVazio.textContent = "Nenhuma magia registrada.";
			ul.appendChild(liVazio);
		}
	} else if (abaFichaAtiva === "recursos") {
		for (const rec of pers.recursos_classe || []) {
			const li = document.createElement("li");
			li.textContent = `${rec.nome}: ${rec.atual}/${rec.maximo} (recarga: ${rec.recarga})`;
			ul.appendChild(li);
		}
		for (const tr of pers.tracos || []) {
			const li = document.createElement("li");
			li.textContent = tr;
			ul.appendChild(li);
		}
		if (!ul.children.length) {
			const liVazio = document.createElement("li");
			liVazio.textContent = "Nenhum recurso registrado.";
			ul.appendChild(liVazio);
		}
	} else if (abaFichaAtiva === "inventario") {
		const m = pers.moedas || {};
		const liMoedas = document.createElement("li");
		liMoedas.textContent = `Moedas: ${m.pl || 0} PL · ${m.po || 0} PO · ${m.pp || 0} PP · ${m.pc || 0} PC`;
		ul.appendChild(liMoedas);
		for (const item of estadoAtual.inventario || []) {
			const li = document.createElement("li");
			li.textContent = `${item.nome} x${item.quantidade}${item.equipado ? " [Equipado]" : ""}`;
			ul.appendChild(li);
		}
	} else if (abaFichaAtiva === "aliados") {
		for (const ali of estadoAtual.aliados || []) {
			const li = document.createElement("li");
			li.textContent = `${ali.nome} (${ali.papel}) — PV ${ali.pv_atual}/${ali.pv_maximo} · CA ${ali.ca}`;
			ul.appendChild(li);
		}
		if (!ul.children.length) {
			const liVazio = document.createElement("li");
			liVazio.textContent = "Nenhum aliado ativo.";
			ul.appendChild(liVazio);
		}
	}

	container.appendChild(ul);
}

function renderizarPainelDireito() {
	if (!estadoAtual) {
		return;
	}
	const camp = estadoAtual.campanha;
	const boxRelogio = document.getElementById("box-relogio");
	boxRelogio.innerHTML = "";
	const diaEl = document.createElement("strong");
	diaEl.textContent = `Dia ${camp.dia_atual}`;
	boxRelogio.appendChild(diaEl);
	boxRelogio.appendChild(document.createTextNode(` · ${camp.hora_formatada}`));
	boxRelogio.appendChild(document.createElement("br"));
	boxRelogio.appendChild(document.createTextNode(`Clima: ${camp.clima}`));

	const boxCombate = document.getElementById("box-combate");
	const tituloCombate = document.getElementById("titulo-combate");
	const listaInit = document.getElementById("lista-iniciativa");
	const combate = estadoAtual.combate;
	const combatentes = estadoAtual.combatentes || [];

	if (combate && combate.ativo && combatentes.length) {
		boxCombate.classList.remove("oculto");
		if (tituloCombate) {
			tituloCombate.textContent = `Batalha (Rodada ${combate.rodada || 1})`;
		}
		listaInit.innerHTML = "";
		const idxAtual = combate.indice_turno % combatentes.length;
		combatentes.forEach((c, idx) => {
			const item = document.createElement("div");
			const classes = ["combatente-item"];
			if (idx === idxAtual) {
				classes.push("turno-ativo");
			}
			if (c.tipo === "inimigo") {
				classes.push("inimigo");
			}
			if (!c.vivo) {
				classes.push("combatente-morto");
			}
			item.className = classes.join(" ");

			let statusTexto = "";
			if (c.tipo === "inimigo") {
				if (!c.vivo || Number(c.pv_atual) <= 0) {
					statusTexto = "Morto";
				} else {
					const ratio = Number(c.pv_maximo) > 0 ? Number(c.pv_atual) / Number(c.pv_maximo) : 1;
					if (ratio >= 1) {
						statusTexto = "Vivo (Ileso)";
					} else if (ratio > 0.5) {
						statusTexto = "Vivo (Ferido)";
					} else if (ratio > 0.25) {
						statusTexto = "Vivo (Muito ferido)";
					} else {
						statusTexto = "Vivo (À beira da morte)";
					}
				}
			} else {
				statusTexto = c.vivo ? `PV ${c.pv_atual}/${c.pv_maximo}` : "Caído";
			}

			const condicoes = Array.isArray(c.condicoes) && c.condicoes.length ? ` · ${c.condicoes.join(", ")}` : "";
			item.textContent = `[${c.iniciativa}] ${c.nome} — ${statusTexto}${condicoes}`;
			listaInit.appendChild(item);
		});
	} else {
		boxCombate.classList.add("oculto");
	}

	const codexEl = document.getElementById("conteudo-codex");
	codexEl.innerHTML = "";
	const ul = document.createElement("ul");
	ul.className = "lista-simples";
	const filtradas = (estadoAtual.entidades || []).filter((e) => e.tipo === abaCodexAtiva);
	for (const ent of filtradas) {
		const li = document.createElement("li");
		li.textContent = `${ent.nome} (${ent.status}) — ${ent.descricao}`;
		ul.appendChild(li);
	}
	if (!filtradas.length) {
		const liVazio = document.createElement("li");
		liVazio.textContent = "Nenhum registro nesta aba.";
		ul.appendChild(liVazio);
	}
	codexEl.appendChild(ul);
}

function renderizarGrid() {
	const painelGrid = document.getElementById("painel-grid");
	const combate = estadoAtual ? estadoAtual.combate : null;

	if (!combate || !combate.ativo || combate.modo !== "combate_grid") {
		painelGrid.classList.add("oculto");
		return;
	}

	painelGrid.classList.remove("oculto");
	if (gridRecolhido) {
		tabuleiroGridEl.classList.add("oculto");
		return;
	}
	tabuleiroGridEl.classList.remove("oculto");

	const largura = combate.largura_grid || 12;
	const altura = combate.altura_grid || 12;
	tabuleiroGridEl.style.gridTemplateColumns = `repeat(${largura}, 1fr)`;
	tabuleiroGridEl.innerHTML = "";

	const combatentes = (estadoAtual.combatentes || []).filter((c) => c.vivo);
	const jogador = combatentes.find((c) => c.tipo === "jogador");
	const obstaculos = combate.obstaculos || [];
	const mapaObs = new Map(obstaculos.map((o) => [`${o.x},${o.y}`, o.tipo]));
	const mapaComb = new Map(combatentes.map((c) => [`${c.pos_x},${c.pos_y}`, c]));

	const restanteM = jogador ? Number(jogador.deslocamento_m) - Number(jogador.deslocamento_usado_m) : 0;

	for (let y = 0; y < altura; y++) {
		for (let x = 0; x < largura; x++) {
			const celula = document.createElement("div");
			celula.className = "celula-grid";
			const chave = `${x},${y}`;
			const obs = mapaObs.get(chave);
			if (obs) {
				celula.classList.add(`obstaculo-${obs}`);
			}

			const ocupante = mapaComb.get(chave);
			if (ocupante) {
				const token = document.createElement("div");
				token.className = `token-grid token-${ocupante.tipo}`;
				token.textContent = ocupante.nome.slice(0, 2).toUpperCase();
				token.title = `${ocupante.nome} (PV ${ocupante.pv_atual}/${ocupante.pv_maximo} · CA ${ocupante.ca})`;
				celula.appendChild(token);
			} else if (jogador && !["parede", "pilar", "agua_profunda"].includes(obs)) {
				const dist = Math.max(Math.abs(x - jogador.pos_x), Math.abs(y - jogador.pos_y)) * 1.5;
				const custo = obs === "dificil" ? dist * 2 : dist;
				if (dist > 0 && custo <= restanteM + 0.01) {
					const rotulo = `Mover para (${x}, ${y}) — ${custo.toFixed(1)}m`;
					celula.classList.add("alcancavel");
					celula.setAttribute("role", "button");
					celula.setAttribute("tabindex", "0");
					celula.setAttribute("aria-label", rotulo);
					celula.dataset.x = String(x);
					celula.dataset.y = String(y);
					celula.title = rotulo;
				}
			}

			tabuleiroGridEl.appendChild(celula);
		}
	}
}

tabuleiroGridEl.addEventListener("click", (e) => {
	const celula = e.target.closest(".celula-grid.alcancavel");
	if (!celula) {
		return;
	}
	moverNoGrid(Number(celula.dataset.x), Number(celula.dataset.y));
}, { signal: controladorEventos.signal });

tabuleiroGridEl.addEventListener("keydown", (e) => {
	if (e.key !== "Enter" && e.key !== " ") {
		return;
	}
	const celula = e.target.closest(".celula-grid.alcancavel");
	if (!celula) {
		return;
	}
	e.preventDefault();
	moverNoGrid(Number(celula.dataset.x), Number(celula.dataset.y));
}, { signal: controladorEventos.signal });

async function moverNoGrid(x, y) {
	limparErroElemento(erroMesaEl);
	try {
		const resp = await fetch(`/api/campanhas/${ID_CAMPANHA}/combate/mover`, {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ x, y }),
		});
		if (!resp.ok) {
			const err = await resp.json().catch(() => ({}));
			mostrarErroElemento(erroMesaEl, err.detail || "Movimento inválido.");
			return;
		}
		const dados = await resp.json();
		estadoAtual = dados.estado;
		renderizarTudo();
	} catch (erro) {
		mostrarErroElemento(erroMesaEl, "Falha de conexão ao mover no grid.");
	}
}

function renderizarTudo() {
	renderizarFicha();
	renderizarPainelDireito();
	renderizarGrid();
}

function renderizarMensagensChat(mensagens) {
	chatEl.innerHTML = "";
	for (const msg of mensagens || []) {
		const el = criarElementoMensagem(msg.papel, msg.conteudo, msg.rolagens || [], msg.id_mensagem ?? null);
		chatEl.appendChild(el.box);
	}
	rolarChatParaFim();
	atualizarBotaoVoltar();
}

async function carregarCampanhaInicial() {
	limparErroElemento(erroMesaEl);
	try {
		const resp = await fetch(`/api/campanhas/${ID_CAMPANHA}`);
		if (!resp.ok) {
			window.location.href = "/";
			return;
		}
		const dados = await resp.json();
		estadoAtual = dados;
		renderizarMensagensChat(dados.mensagens || []);
		renderizarTudo();
	} catch (erro) {
		mostrarErroElemento(erroMesaEl, "Não foi possível carregar os dados da campanha.");
	}
}

async function voltarTurno(idMensagem = null, previewTexto = "") {
	if (enviandoTurno) {
		return;
	}
	const resumo = (previewTexto || "").trim().slice(0, 80);
	const pergunta = idMensagem != null
		? `Desfazer a ação "${resumo}${previewTexto && previewTexto.trim().length > 80 ? "..." : ""}" e tudo o que aconteceu depois dela (incluindo ficha, inventário, combate e Codex)?`
		: "Desfazer a última mensagem enviada e reverter todas as alterações desse turno (incluindo ficha, inventário, combate e Codex)?";
	if (!window.confirm(pergunta)) {
		return;
	}

	limparErroElemento(erroMesaEl);
	if (btnVoltarTurno) {
		btnVoltarTurno.disabled = true;
	}
	try {
		const resp = await fetch(`/api/campanhas/${ID_CAMPANHA}/voltar`, {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ id_mensagem: idMensagem }),
		});
		const dados = await resp.json().catch(() => null);
		if (!resp.ok) {
			const detalhe = dados && dados.detail ? dados.detail : `HTTP ${resp.status}`;
			mostrarErroElemento(erroMesaEl, `Não foi possível voltar o turno: ${detalhe}`);
			return;
		}
		estadoAtual = dados.estado;
		renderizarMensagensChat(dados.estado.mensagens || []);
		renderizarTudo();
		if (!campoAcao.value.trim() && dados.texto_restaurado) {
			campoAcao.value = dados.texto_restaurado;
		}
		if (!dados.estado_restaurado) {
			mostrarErroElemento(erroMesaEl, "Mensagens removidas. Esse turno era anterior ao sistema de checkpoints e não possuía snapshot de ficha/estado.");
		}
		campoAcao.focus();
	} catch (erro) {
		mostrarErroElemento(erroMesaEl, `Falha de conexão ao voltar turno: ${erro.message || erro}`);
	} finally {
		atualizarBotaoVoltar();
	}
}

async function enviarAcao(texto) {
	if (enviandoTurno || !texto.trim()) {
		return;
	}
	limparErroElemento(erroMesaEl);
	enviandoTurno = true;
	btnEnviar.disabled = true;
	atualizarBotaoVoltar();
	campoAcao.value = "";

	const msgJog = criarElementoMensagem("jogador", texto.trim(), [], null);
	chatEl.appendChild(msgJog.box);

	const msgMestre = criarElementoMensagem("mestre", "", [], null);
	chatEl.appendChild(msgMestre.box);
	indicadorEl.textContent = "O Mestre está pensando...";
	indicadorEl.classList.remove("oculto");
	rolarChatParaFim();

	let textoMestre = "";
	let erroRecebido = false;

	function registrarErroTurno(mensagem) {
		erroRecebido = true;
		msgMestre.mostrarErroInline(mensagem);
		mostrarErroElemento(erroMesaEl, mensagem);
	}

	function processarBlocoSSE(bloco) {
		const linhas = bloco.split(/\r?\n/);
		let evento = "message";
		let dadoStr = "";
		for (const l of linhas) {
			if (l.startsWith("event:")) {
				evento = l.slice(6).trim();
			} else if (l.startsWith("data:")) {
				dadoStr += l.slice(5).trim();
			}
		}
		if (!dadoStr) {
			return;
		}
		let payload = null;
		try {
			payload = JSON.parse(dadoStr);
		} catch (erroParse) {
			registrarErroTurno(`Resposta inválida do servidor durante o stream (${erroParse.message}).`);
			return;
		}
		if (evento === "inicio") {
			if (payload && payload.id_mensagem_jogador != null) {
				msgJog.definirIdMensagem(payload.id_mensagem_jogador);
			}
		} else if (evento === "status") {
			if (payload && payload.mensagem) {
				indicadorEl.textContent = payload.mensagem;
				indicadorEl.classList.remove("oculto");
			}
		} else if (evento === "texto") {
			indicadorEl.classList.add("oculto");
			textoMestre += payload.conteudo;
			msgMestre.atualizarConteudo(textoMestre);
			rolarChatParaFim();
		} else if (evento === "ferramenta") {
			indicadorEl.textContent = `Executando regra: ${payload.nome}...`;
			indicadorEl.classList.remove("oculto");
		} else if (evento === "rolagem") {
			msgMestre.rolagensBox.classList.remove("oculto");
			msgMestre.rolagensBox.appendChild(criarBadgeRolagem(payload));
			rolarChatParaFim();
		} else if (evento === "estado") {
			estadoAtual = payload;
			renderizarTudo();
		} else if (evento === "erro") {
			registrarErroTurno(payload && payload.mensagem ? payload.mensagem : "Erro desconhecido ao processar turno.");
		}
	}

	try {
		const resp = await fetch(`/api/campanhas/${ID_CAMPANHA}/acao`, {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ texto: texto.trim() }),
		});

		if (!resp.ok || !resp.body) {
			let detalheErro = `HTTP ${resp.status}`;
			const corpoTexto = await resp.text().catch(() => "");
			if (corpoTexto) {
				try {
					const jsonErro = JSON.parse(corpoTexto);
					if (jsonErro && jsonErro.detail) {
						detalheErro = jsonErro.detail;
					}
				} catch (_e) {
					detalheErro = corpoTexto.slice(0, 180);
				}
			}
			registrarErroTurno(`Erro ao enviar ação para o servidor: ${detalheErro}`);
			return;
		}

		const tipoConteudo = (resp.headers.get("content-type") || "").toLowerCase();
		if (!tipoConteudo.includes("text/event-stream")) {
			registrarErroTurno(`O servidor respondeu com formato inesperado (${tipoConteudo || "sem content-type"}). Se estiver atrás de autenticação, recarregue a página.`);
			return;
		}

		const leitor = resp.body.getReader();
		const decodificador = new TextDecoder("utf-8");
		let buffer = "";

		while (true) {
			const { done, value } = await leitor.read();
			if (done) {
				break;
			}
			buffer += decodificador.decode(value, { stream: true });
			const blocos = buffer.split(/\r?\n\r?\n/);
			buffer = blocos.pop();

			for (const bloco of blocos) {
				processarBlocoSSE(bloco);
			}
		}

		buffer += decodificador.decode();
		if (buffer.trim()) {
			processarBlocoSSE(buffer);
		}

		if (!erroRecebido && !textoMestre.trim()) {
			registrarErroTurno("O Mestre encerrou a conexão sem retornar nenhuma resposta. Você pode usar 'Voltar turno' para desfazer e tentar novamente.");
		}
	} catch (erro) {
		const detalhe = erro && erro.message ? erro.message : String(erro);
		registrarErroTurno(`Falha de conexão ao receber resposta do Mestre: ${detalhe}`);
	} finally {
		indicadorEl.classList.add("oculto");
		enviandoTurno = false;
		btnEnviar.disabled = false;
		atualizarBotaoVoltar();
		campoAcao.focus();
	}

	if (!erroRecebido && narracaoAuto && textoMestre.trim() && msgMestre.iniciarAudio) {
		msgMestre.iniciarAudio();
	}
}

if (btnVoltarTurno) {
	btnVoltarTurno.addEventListener("click", () => voltarTurno(null), { signal: controladorEventos.signal });
}

document.getElementById("form-acao").addEventListener("submit", (e) => {
	e.preventDefault();
	enviarAcao(campoAcao.value);
}, { signal: controladorEventos.signal });

campoAcao.addEventListener("keydown", (e) => {
	if (e.key === "Enter" && !e.shiftKey) {
		e.preventDefault();
		enviarAcao(campoAcao.value);
	}
}, { signal: controladorEventos.signal });

document.getElementById("abas-ficha").addEventListener("click", (e) => {
	const btn = e.target.closest(".aba-btn");
	if (!btn) {
		return;
	}
	abaFichaAtiva = btn.dataset.aba;
	for (const b of document.querySelectorAll("#abas-ficha .aba-btn")) {
		b.classList.toggle("ativa", b === btn);
	}
	renderizarConteudoAbaFicha();
}, { signal: controladorEventos.signal });

document.getElementById("abas-codex").addEventListener("click", (e) => {
	const btn = e.target.closest(".aba-btn");
	if (!btn) {
		return;
	}
	abaCodexAtiva = btn.dataset.codex;
	for (const b of document.querySelectorAll("#abas-codex .aba-btn")) {
		b.classList.toggle("ativa", b === btn);
	}
	renderizarPainelDireito();
}, { signal: controladorEventos.signal });

document.getElementById("btn-recolher-grid").addEventListener("click", () => {
	gridRecolhido = !gridRecolhido;
	document.getElementById("btn-recolher-grid").textContent = gridRecolhido ? "Expandir" : "Recolher";
	renderizarGrid();
}, { signal: controladorEventos.signal });

const modalEditar = document.getElementById("modal-editar-ficha");
document.getElementById("btn-editar-ficha").addEventListener("click", () => {
	if (!estadoAtual) {
		return;
	}
	limparErroElemento(erroEditarEl);
	const p = estadoAtual.personagem;
	document.getElementById("ed-nome").value = p.nome;
	document.getElementById("ed-especie").value = p.especie;
	document.getElementById("ed-antecedente").value = p.antecedente;
	document.getElementById("ed-classe").value = p.classe;
	document.getElementById("ed-nivel").value = p.nivel;
	document.getElementById("ed-ca").value = p.ca;
	document.getElementById("ed-pv-atual").value = p.pv_atual;
	document.getElementById("ed-pv-maximo").value = p.pv_maximo;
	document.getElementById("ed-pv-temp").value = p.pv_temporario;
	document.getElementById("ed-deslocamento").value = p.deslocamento_m;
	document.getElementById("ed-for").value = p.forca;
	document.getElementById("ed-des").value = p.destreza;
	document.getElementById("ed-con").value = p.constituicao;
	document.getElementById("ed-int").value = p.inteligencia;
	document.getElementById("ed-sab").value = p.sabedoria;
	document.getElementById("ed-car").value = p.carisma;
	document.getElementById("ed-exaustao").value = p.nivel_exaustao;
	document.getElementById("ed-concentracao").value = p.concentracao_magia || "";
	document.getElementById("ed-inspiracao").checked = Boolean(p.inspiracao_heroica);
	abrirModal(modalEditar, document.getElementById("ed-nome"));
}, { signal: controladorEventos.signal });

document.getElementById("btn-fechar-editar").addEventListener("click", () => {
	fecharModal(modalEditar);
}, { signal: controladorEventos.signal });

document.getElementById("form-editar-ficha").addEventListener("submit", async (e) => {
	e.preventDefault();
	limparErroElemento(erroEditarEl);
	const payload = {
		nome: document.getElementById("ed-nome").value,
		especie: document.getElementById("ed-especie").value,
		antecedente: document.getElementById("ed-antecedente").value,
		classe: document.getElementById("ed-classe").value,
		nivel: Number(document.getElementById("ed-nivel").value),
		ca: Number(document.getElementById("ed-ca").value),
		pv_atual: Number(document.getElementById("ed-pv-atual").value),
		pv_maximo: Number(document.getElementById("ed-pv-maximo").value),
		pv_temporario: Number(document.getElementById("ed-pv-temp").value),
		deslocamento_m: Number(document.getElementById("ed-deslocamento").value),
		forca: Number(document.getElementById("ed-for").value),
		destreza: Number(document.getElementById("ed-des").value),
		constituicao: Number(document.getElementById("ed-con").value),
		inteligencia: Number(document.getElementById("ed-int").value),
		sabedoria: Number(document.getElementById("ed-sab").value),
		carisma: Number(document.getElementById("ed-car").value),
		nivel_exaustao: Number(document.getElementById("ed-exaustao").value),
		concentracao_magia: document.getElementById("ed-concentracao").value,
		inspiracao_heroica: document.getElementById("ed-inspiracao").checked,
	};
	try {
		const resp = await fetch(`/api/campanhas/${ID_CAMPANHA}/personagem`, {
			method: "PUT",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify(payload),
		});
		if (!resp.ok) {
			mostrarErroElemento(erroEditarEl, "Erro ao salvar alterações da ficha.");
			return;
		}
		estadoAtual = await resp.json();
		renderizarTudo();
		fecharModal(modalEditar);
	} catch (erro) {
		mostrarErroElemento(erroEditarEl, "Falha de conexão ao salvar ficha.");
	}
}, { signal: controladorEventos.signal });

const modalRolar = document.getElementById("modal-rolar");
document.getElementById("btn-abrir-rolar").addEventListener("click", () => {
	limparErroElemento(erroRolarEl);
	abrirModal(modalRolar, document.getElementById("rol-exp"));
}, { signal: controladorEventos.signal });
document.getElementById("btn-fechar-rolar").addEventListener("click", () => fecharModal(modalRolar), { signal: controladorEventos.signal });

document.getElementById("form-rolar").addEventListener("submit", async (e) => {
	e.preventDefault();
	limparErroElemento(erroRolarEl);
	const payload = {
		expressao: document.getElementById("rol-exp").value,
		vantagem: document.getElementById("rol-vantagem").value,
		motivo: document.getElementById("rol-motivo").value,
	};
	try {
		const resp = await fetch(`/api/campanhas/${ID_CAMPANHA}/rolar`, {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify(payload),
		});
		if (!resp.ok) {
			mostrarErroElemento(erroRolarEl, "Expressão de dado inválida.");
			return;
		}
		const dados = await resp.json();
		const el = criarElementoMensagem("sistema", `Rolagem manual (${payload.motivo})`, [dados.badge]);
		chatEl.appendChild(el.box);
		rolarChatParaFim();
		fecharModal(modalRolar);
	} catch (erro) {
		mostrarErroElemento(erroRolarEl, "Falha de conexão ao rolar dado.");
	}
}, { signal: controladorEventos.signal });

const modalSrd = document.getElementById("modal-srd");
document.getElementById("btn-abrir-srd").addEventListener("click", () => {
	abrirModal(modalSrd, document.getElementById("srd-busca"));
}, { signal: controladorEventos.signal });
document.getElementById("btn-fechar-srd").addEventListener("click", () => fecharModal(modalSrd), { signal: controladorEventos.signal });

for (const modal of [modalEditar, modalRolar, modalSrd]) {
	modal.addEventListener("click", (e) => {
		if (e.target === modal) {
			fecharModal(modal);
		}
	}, { signal: controladorEventos.signal });
}

document.addEventListener("keydown", (e) => {
	if (e.key !== "Escape") {
		return;
	}
	for (const modal of [modalEditar, modalRolar, modalSrd]) {
		if (!modal.classList.contains("oculto")) {
			fecharModal(modal);
			break;
		}
	}
}, { signal: controladorEventos.signal });

document.getElementById("form-srd").addEventListener("submit", async (e) => {
	e.preventDefault();
	const cat = document.getElementById("srd-categoria").value;
	const busca = document.getElementById("srd-busca").value;
	const box = document.getElementById("srd-resultados");
	box.innerHTML = "";
	try {
		const resp = await fetch(`/api/srd?categoria=${encodeURIComponent(cat)}&busca=${encodeURIComponent(busca)}`);
		if (!resp.ok) {
			throw new Error("Erro ao consultar SRD.");
		}
		const dados = await resp.json();
		for (const item of dados.resultados || []) {
			const li = document.createElement("li");
			const titulo = document.createElement("strong");
			titulo.textContent = item.nome || "";
			const desc = document.createElement("span");
			desc.className = "meta-texto";
			desc.style.whiteSpace = "pre-wrap";
			desc.textContent = item.descricao || "";
			li.appendChild(titulo);
			li.appendChild(document.createElement("br"));
			li.appendChild(desc);
			box.appendChild(li);
		}
		if (!dados.resultados || !dados.resultados.length) {
			const liVazio = document.createElement("li");
			liVazio.textContent = "Nenhum resultado encontrado no SRD 5.2.";
			box.appendChild(liVazio);
		}
	} catch (erro) {
		const liErro = document.createElement("li");
		liErro.textContent = "Não foi possível consultar o SRD 5.2.";
		box.appendChild(liErro);
	}
}, { signal: controladorEventos.signal });

btnToggleNarracao.addEventListener("click", () => {
	narracaoAuto = !narracaoAuto;
	localStorage.setItem("mestre_dnd_narrar_auto", String(narracaoAuto));
	atualizarBotaoNarracao();
}, { signal: controladorEventos.signal });

btnPararAudio.addEventListener("click", () => {
	pararAudioAtual();
}, { signal: controladorEventos.signal });

function escolherMimeGravacao() {
	if (typeof MediaRecorder === "undefined" || typeof MediaRecorder.isTypeSupported !== "function") {
		return "";
	}
	const candidatos = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"];
	for (const tipo of candidatos) {
		if (MediaRecorder.isTypeSupported(tipo)) {
			return tipo;
		}
	}
	return "";
}

async function enviarAudioParaTranscricao(blob, mimeType) {
	limparErroElemento(erroMesaEl);
	btnGravarAudio.disabled = true;
	btnGravarAudio.textContent = "Transcrevendo...";
	try {
		const extensao = mimeType.includes("ogg") ? "ogg" : (mimeType.includes("mp4") ? "m4a" : "webm");
		const formData = new FormData();
		formData.append("arquivo", blob, `gravacao.${extensao}`);
		const resp = await fetch("/api/audio/transcrever", {
			method: "POST",
			body: formData,
		});
		if (!resp.ok) {
			const erro = await resp.json().catch(() => ({}));
			mostrarErroElemento(erroMesaEl, erro.detail || "Não foi possível transcrever o áudio.");
			return;
		}
		const dados = await resp.json();
		const textoTranscrito = (dados.texto || "").trim();
		if (textoTranscrito) {
			const atual = campoAcao.value.trim();
			campoAcao.value = atual ? `${atual} ${textoTranscrito}` : textoTranscrito;
			campoAcao.focus();
		}
	} catch (erro) {
		mostrarErroElemento(erroMesaEl, "Falha de conexão ao transcrever o áudio.");
	} finally {
		btnGravarAudio.disabled = false;
		btnGravarAudio.textContent = "Gravar áudio";
	}
}

btnGravarAudio.addEventListener("click", async () => {
	limparErroElemento(erroMesaEl);
	if (gravandoAudio && gravadorMidia) {
		gravadorMidia.stop();
		return;
	}
	if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {
		mostrarErroElemento(erroMesaEl, "Gravação de áudio não suportada neste navegador ou contexto.");
		return;
	}

	try {
		streamMicrofone = await navigator.mediaDevices.getUserMedia({ audio: true });
	} catch (erro) {
		mostrarErroElemento(erroMesaEl, "Permissão de microfone negada ou indisponível.");
		return;
	}

	const mime = escolherMimeGravacao();
	gravadorMidia = mime ? new MediaRecorder(streamMicrofone, { mimeType: mime }) : new MediaRecorder(streamMicrofone);
	chunksAudio = [];
	gravandoAudio = true;
	btnGravarAudio.textContent = "Parar gravação";
	btnGravarAudio.classList.add("btn-gravando");

	gravadorMidia.addEventListener("dataavailable", (e) => {
		if (e.data && e.data.size > 0) {
			chunksAudio.push(e.data);
		}
	}, { signal: controladorEventos.signal });

	gravadorMidia.addEventListener("stop", async () => {
		gravandoAudio = false;
		btnGravarAudio.classList.remove("btn-gravando");
		if (streamMicrofone) {
			for (const track of streamMicrofone.getTracks()) {
				track.stop();
			}
			streamMicrofone = null;
		}
		const mimeFinal = gravadorMidia.mimeType || mime || "audio/webm";
		const blob = new Blob(chunksAudio, { type: mimeFinal });
		chunksAudio = [];
		gravadorMidia = null;
		if (blob.size > 0) {
			await enviarAudioParaTranscricao(blob, mimeFinal);
		} else {
			btnGravarAudio.textContent = "Gravar áudio";
		}
	}, { signal: controladorEventos.signal });

	gravadorMidia.start();
}, { signal: controladorEventos.signal });

atualizarBotaoNarracao();
carregarCampanhaInicial();
