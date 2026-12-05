# Assistente Bit — robozinho de acessibilidade

Assistente para pessoas **cegas e com mobilidade reduzida**, inclusive quem usa só uma mão e não consegue ler braile. Tudo funciona **por voz ou pelo teclado**, e tudo que o assistente faz é **falado em voz alta**. Ele funciona junto com o DOSVOX.

## O que ele faz

| Recurso | Como pedir (exemplos) |
|---|---|
| **Descrever a cena pela webcam** | "Bit, o que você está vendo?" · Ctrl+Alt+D |
| **Ler um papel, livro ou rótulo** | "Bit, leia este papel" · Ctrl+Alt+L |
| **Quem está na sala** | "Bit, quem está aqui?" |
| **Perguntar sobre a imagem** | depois de uma descrição: "de que cor é a camisa dele?" |
| **Descrever a tela do computador** | "Bit, descreva a tela" · Ctrl+Alt+T |
| **Abrir programas** | "Bit, abra o navegador", "abra o Word" |
| **Abrir arquivos** | "Bit, abra o arquivo relatório final" |
| **Robozinho na área de trabalho** | "liste a área de trabalho", "vá até a lixeira", "clique no Chrome" |
| **Manutenção preventiva** | "status do computador", "processos pesados", "limpar temporários", "esvaziar lixeira", "fazer manutenção" · Ctrl+Alt+S |
| **Conversar / tirar dúvidas** | qualquer pergunta: "Bit, o que é uma árvore AVL?" |
| Outros | "que horas são", "que dia é hoje", "repita", "pare", "ajuda" |

Quando houver mais de uma opção (por exemplo, dois arquivos com nome parecido), o Bit lê a lista numerada e a pessoa responde só o número ("o segundo", "3"). Ações que apagam algo para sempre (esvaziar lixeira) pedem confirmação ("sim" ou "não").

### Atalhos de teclado
Todos com **Ctrl+Alt**, que ficam à esquerda do teclado (dá para usar com uma mão):

| Atalho | Ação |
|---|---|
| Ctrl+Alt+**Espaço** | Falar um comando (toca dois bipes subindo: pode falar) |
| Ctrl+Alt+**C** | **Digitar** um comando (cada letra é falada; Enter envia, Esc cancela) |
| Ctrl+Alt+**D** | Descrever a cena (webcam) |
| Ctrl+Alt+**L** | Ler texto (webcam) |
| Ctrl+Alt+**T** | Descrever a tela |
| Ctrl+Alt+**S** | Status do computador |
| Ctrl+Alt+**R** | Repetir a última fala |
| Ctrl+Alt+**X** | Parar de falar |
| Ctrl+Alt+**A** | Ajuda |

Se algum atalho brigar com o DOSVOX, troque em `config.json` (seção `"atalhos"`).

**Escuta contínua:** com o microfone ligado, basta dizer **"Bit"** e o pedido, sem tocar no teclado. Se ele disser só "Bit", o assistente bipa e espera o pedido.

> Algumas condições de saúde mudam a voz com o tempo. Por isso **todo comando de voz também pode ser digitado** (Ctrl+Alt+C), e os comandos são frases curtas.

### O robozinho
O Bit é um robô sobre rodas que fica na área de trabalho. Quando a pessoa pede para abrir um ícone, ele anda até o lugar real do ícone, "toca" nele e comemora. O que ele fala aparece num balão, para quem estiver por perto acompanhar. De vez em quando ele dá um passeio curto (dá para desligar em `robo_passear_sozinho`).

### Manutenção preventiva
- A cada 30 minutos verifica **disco quase cheio, memória alta, bateria baixa e muitos dias sem reiniciar**, e avisa por voz (o mesmo aviso só se repete depois de 4 horas).
- "Fazer manutenção" faz a revisão completa: status, limpeza de arquivos temporários com mais de 24 horas, saúde do disco (SMART pelo Windows) e quantidade de programas que abrem com o Windows.
- Só apaga arquivos em pastas temporárias. Arquivos em uso são ignorados. Tudo fica registrado em `historico_manutencao.log`.

## Instalação (Windows 10/11)

Peça para alguém que enxerga ajudar nesta parte (só precisa fazer uma vez):

1. Instale o **Python 3.11 ou mais novo** em [python.org](https://www.python.org/downloads/), marcando **"Add Python to PATH"**.
2. Copie esta pasta para o computador, por exemplo `C:\AssistenteBit`.
3. Crie uma chave da IA em [console.anthropic.com](https://console.anthropic.com/) e grave-a no Windows (no Prompt de Comando):
   ```
   setx ANTHROPIC_API_KEY "cole-a-chave-aqui"
   ```
4. Dê dois cliques em **`iniciar.bat`**. Na primeira vez ele instala tudo (demora alguns minutos). Depois o Bit diz "Olá".
5. Para iniciar junto com o Windows: tecle Win+R, digite `shell:startup`, Enter, e coloque lá um atalho para o `iniciar.bat`.

Na primeira execução é criado o `config.json` (ele **não vai para o GitHub**). Preencha `nome_usuario` e, em `perfil_usuario`, descreva a pessoa e suas necessidades: a IA usa isso para adaptar as respostas. Ali também dá para ajustar velocidade da voz, atalhos, nome do robô, apelidos de programas (`"apelidos_programas"`, por exemplo `"dosvox": "C:\\winvox\\dosvox.exe"`) e limites dos avisos.

**O que precisa de internet:** descrever imagens, conversar e o reconhecimento de voz. Sem internet continuam funcionando os atalhos, o modo de digitar, abrir programas e arquivos, o robô e a manutenção.

## Privacidade
As fotos da webcam e da tela só são enviadas para a IA quando a pessoa pede uma descrição. Nada é gravado em disco. A chave da IA fica em variável de ambiente, nunca no código.

## Para desenvolvedores
```
assistente/
  fala.py          voz (SAPI do Windows, com interrupção) e bipes
  escuta.py        microfone, palavra de ativação
  comandos.py      entende a frase (local primeiro, IA se não reconhecer) e executa
  ia.py            Claude: descrição de imagens, interpretação de comandos, conversa
  visao.py         foto da webcam e da tela
  programas.py     encontra e abre programas (menu Iniciar, área de trabalho) e arquivos
  area_trabalho.py ícones e posições na tela (UI Automation)
  robo.py          o robozinho animado (tkinter)
  manutencao.py    medições, limpeza, alertas e monitor
app.py             liga tudo e registra os atalhos
```
Testes: `python -m pytest testes`

## Página de instalação assistida (para publicar)
A pasta `site/` gera uma página de download acessível e um instalador que **fala cada passo** e só usa o teclado (instala o Python se preciso, baixa o assistente, pergunta nome e chave da IA, cria atalhos e liga o Bit; sem senha de administrador).

```
python site/montar.py https://bit.concordy.dev.br
```
Isso cria `site/publicar/` (página, instalador `.bat`, o arquivo `i` para o comando do Win+R e o ZIP do programa). Publique essa pasta no endereço informado. O endereço precisa ser o mesmo onde a pasta ficar, porque o instalador baixa o ZIP de lá.
