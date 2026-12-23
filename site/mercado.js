"use strict";

const modelos = __MODELOS__;
const seletor = document.querySelector("#modelo");
const meses = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov"];
for (const [chave, modelo] of Object.entries(modelos)) {
  seletor.add(new Option(modelo.nome, chave, false, chave === "DAF/XF 530"));
}

function mostrarSerie() {
  const {mensais, acumulado, posicao, segmento} = modelos[seletor.value];
  document.querySelector("#total").textContent = acumulado.toLocaleString("pt-BR");
  document.querySelector("#posicao").textContent = posicao + "º no Brasil · " + segmento;
  document.querySelector("#lacunas").hidden = !mensais.includes(null);
  const maximo = Math.max(1, ...mensais);
  const colunas = mensais.map((valor, indice) => {
    const coluna = document.createElement("div");
    const numero = document.createElement("b");
    const barra = document.createElement("i");
    const mes = document.createElement("span");
    numero.textContent = valor === null ? "—" : valor.toLocaleString("pt-BR");
    barra.style.setProperty("--h", 100 * valor / maximo + "px");
    barra.style.setProperty("--w", 100 * valor / maximo + "%");
    mes.textContent = meses[indice];
    coluna.append(numero, barra, mes);
    return coluna;
  });
  document.querySelector("#serie").replaceChildren(...colunas);
}
seletor.addEventListener("change", mostrarSerie);
mostrarSerie();

const selecaoFrota = document.querySelector("#modeloFrota");
const catalogo = __CATALOGO__;
for (const [modelo, nome] of Object.entries(catalogo)) {
  selecaoFrota.add(new Option(nome, modelo, false, modelo === "M.BENZ/AXOR 3344S"));
}
selecaoFrota.onchange = () => mostrarFrota(selecaoFrota.value);
selecaoFrota.onchange();

mostrarCobertura();
