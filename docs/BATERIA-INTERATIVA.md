# Bateria automotiva interativa

Rota: `/categorias/bateria`. O módulo aparece antes dos filtros e conteúdos já existentes da categoria.

## Exploração

- Bateria chumbo-ácido inundada genérica de seis elementos, com carcaça arredondada, nervuras, tampa, polos cônicos, placas porosas, separador com nervuras e grade expandida vazada.
- Vistas montada, em corte didático e explodida; controle de separação, rotação por arraste, zoom, restauração da câmera e animação de montagem/desmontagem.
- Seleção direta no modelo, pelos 12 números, pela lista ou pelas imagens e nomes do catálogo. A seleção destaca a peça e mostra sua função e seus detalhes.
- Na vista montada, partículas representam elétrons no circuito externo. O modo de recarga inverte o sentido. O movimento de separação é exclusivamente didático; as placas não se deslocam durante o funcionamento real.
- A lista e as imagens continuam disponíveis quando WebGL não pode ser utilizado. Movimento reduzido e visibilidade da página são respeitados.

## Componentes

1. Tampas dos elementos.
2. Indicador de carga (olho mágico).
3. Polos terminais positivo e negativo.
4. Tampa com respiros e pastilhas de segurança.
5. Caixa e divisórias dos elementos.
6. Bloco de placas positivas e negativas.
7. Conexões internas e barramentos.
8. Separador isolante microporoso.
9. Grade negativa expandida.
10. Bandeira ou lingueta de ligação.
11. Placa negativa com material ativo.
12. Placa positiva com material ativo.

Os barramentos unem placas de mesma polaridade dentro de cada elemento; cinco pontes unem elementos vizinhos em série. A lingueta é apresentada separadamente para identificação, embora normalmente integre a placa e sua ligação.

## Narração

Reutiliza `use-part-narration.ts` e `part-narration-controls.tsx`, também usados na suspensão. Ao clicar, o navegador lê o nome e a função em português; é possível silenciar a leitura automática, repetir ou interromper. Não há fala automática ao abrir a página, API de voz paga ou envio do texto a uma integração do portal. A disponibilidade e a voz dependem do navegador e do sistema; o conteúdo escrito permanece visível.

## Imagens e manutenção

`public/images/battery/` contém a vista geral e 12 imagens individuais originais de 640 × 640 px. São **renderizações 3D didáticas**, identificadas como tal na página, produzidas com a mesma geometria do modelo interativo. A referência enviada orientou a construção; não foi republicada como fotografia do portal.

Após alterar a geometria, regenere as imagens na raiz do repositório:

```bash
node scripts/render-battery-artwork.mjs
```

O script usa esbuild e Playwright com Chromium, abre apenas um servidor local temporário e o encerra ao concluir. Pode usar `CHROMIUM_PATH` para indicar outro executável compatível.

Arquivos principais:

- `src/lib/battery-parts.ts`: nomes, funções, inspeções e filtros.
- `src/lib/battery-model.ts`: geometria, materiais, seleção e poses.
- `src/lib/battery-renderer.ts`: câmera, animação, etiquetas e seleção por raycasting.
- `src/components/battery-explorer.tsx`: interface, catálogo, narração e informações técnicas.
- `src/components/battery/battery.css`: aparência e adaptação ao celular.

## Referências técnicas

- [Moura — EFB e AGM](https://www.moura.com.br/pdf/EFB_AGM.pdf).
- [Moura — indicador de carga](https://www.moura.com.br/blog/indicador-de-carga-moura).
- [Heliar — tecnologia](https://www.heliar.com/a-heliar/tecnologia).

A página distingue bateria inundada, EFB e AGM. O olho mágico representa um único elemento e não substitui testes. Valores de tensão e critérios de aprovação dependem da aplicação e das condições de ensaio. O corte é virtual: não é orientação para abrir uma bateria real.

## Verificação

```bash
node --import tsx --test tests/battery.test.tsx tests/suspension.test.ts tests/suspension-ui.test.tsx tests/part-narration.test.tsx
npx tsc --noEmit
npx playwright test tests/browser/battery.spec.ts
```

Os testes de navegador utilizam `TEST_BASE_URL` e a base local de testes do projeto. Verificam computador e celular, clique na malha 3D, seleção dos 12 componentes, imagens, texto enviado à síntese de voz simulada, pausa, animação, zoom, filtros, ausência de WebGL, temas, acessibilidade e ausência de transbordamento horizontal. A voz audível depende do dispositivo e não é validada pelo mock.

## Atualização na Hostinger

Após disponibilizar o commit em `origin/main`, execute no terminal da VPS:

```bash
cd /opt/edson-oficina &&
bash scripts/hostinger.sh backup &&
git pull --ff-only origin main &&
bash scripts/hostinger.sh build &&
bash scripts/hostinger.sh start
```

Depois confira `https://edson-oficina.tech/categorias/bateria`. Essa atualização não exige recriar o banco, importar dados ou configurar chaves de API. O envio ao GitHub, sozinho, não atualiza a VPS.
