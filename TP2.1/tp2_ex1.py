import marimo

__generated_with = "0.24.2"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Trabalho Prático 2 — Exercício 1
    ## *Game of Life* como máquina de estados finita

    ### Problema

    Modelar uma versão finita do *Game of Life* de Conway: uma grelha
    $N \times N$ ($N > 16$) de células normais, rodeada por uma borda de células
    constantes (aleatórias em cima e à esquerda, mortas em baixo e à direita),
    que evolui segundo a regra **B3/S23**.

    Pretende-se:

    1. construir uma **FSM** do autómato, com transições **síncronas** (todas as
       células mudam ao mesmo tempo) ou **assíncronas** (uma célula de cada vez);
    2. provar, ou obter contra-exemplos para:
        - **P1** — nunca se alcança o estado de erro (todas as células mortas);
        - **P2** — nenhuma célula fica permanentemente morta ou viva.

    ### Abordagem

    O autómato é modelado como um sistema de transição (como os FOTS das aulas),
    com o estado representado por variáveis booleanas do **Z3** e os predicados
    `init` e `trans`. A P1 é verificada com *bounded model checking* e
    *k-indução*; a P2 com *bounded model checking* com ciclo (*lasso*).
    """)
    return


@app.cell
def _():
    import marimo as mo
    from z3 import Bool, BoolVal, And, Or, Not, If, Sum, Solver, sat, unsat, is_true
    import random
    import time

    return (
        And,
        Bool,
        BoolVal,
        If,
        Not,
        Or,
        Solver,
        Sum,
        is_true,
        mo,
        random,
        sat,
        time,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### Parâmetros

    - `N` — dimensão da grelha de células normais (o enunciado exige $N > 16$);
    - `SINCRONO` — escolhe a relação de transição, como pedido no enunciado:
      `True` para a síncrona, `False` para a assíncrona;
    - `SEED` — semente do gerador aleatório usado nas células iniciais, para que
      os resultados sejam **reprodutíveis**.
    """)
    return


@app.cell
def _():
    N = 17
    SINCRONO = True
    SEED = 42
    return N, SEED, SINCRONO


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Células iniciais e finais

    A grelha de células normais está rodeada por uma moldura de células com
    valores constantes:

    - **iniciais** — um dos índices é $0$ (e nenhum é $N+1$): $2N+1$ células,
      com valor sorteado com probabilidade $1/2$;
    - **finais** — as restantes com um índice igual a $N+1$: $2N+3$ células,
      sempre mortas.

    Estes valores são guardados na matriz `borda`, de dimensão $(N+2)\times(N+2)$,
    onde as posições das células normais ficam a `None`. Como nunca mudam, são
    usados no `declare` como constantes e não como variáveis do solver. A semente
    `SEED` garante que o sorteio é sempre o mesmo.
    """)
    return


@app.cell
def _(N, SEED, random):
    def gera_borda(N, seed):
        rng = random.Random(seed)
        borda = [[None] * (N + 2) for _ in range(N + 2)]
        for i in range(N + 2):
            for j in range(N + 2):
                if (i == 0 or j == 0) and i <= N and j <= N:
                    # célula inicial: 0 ou 1 sorteado com probabilidade 1/2
                    borda[i][j] = rng.randint(0, 1)
                elif i == N + 1 or j == N + 1:
                    # célula final: sempre morta
                    borda[i][j] = 0
                # caso contrário fica None: célula normal
        return borda

    borda = gera_borda(N, SEED) 
    return (borda,)


@app.cell
def _(N, borda):
    _normais = sum(1 for _l in borda for _v in _l if _v is None)
    _constantes = sum(1 for _l in borda for _v in _l if _v is not None)
    print("normais:", _normais, " esperado:", N * N)
    print("constantes:", _constantes, " esperado:", (2*N + 1) + (2*N + 3))

    for _linha in borda:
        print(" ".join("." if _v is None else str(_v) for _v in _linha))
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Estado: células normais

    O estado do sistema é formado pelas $N^2$ células normais, cada uma
    representada por uma variável booleana do Z3 (viva = `True`, morta = `False`).

    Tal como na ficha 7, para descrever uma execução com vários passos precisamos
    de várias **cópias** das variáveis de estado: a função `declare(k)` cria a
    $k$-ésima cópia. Cada cópia é uma matriz $(N+2)\times(N+2)$: nas posições das
    células normais ficam variáveis `Bool`; nas das células iniciais e finais
    ficam as respetivas constantes `BoolVal`.
    """)
    return


@app.cell
def _(Bool, BoolVal, N, borda):
    #corre antes a função gera_borda, que cria a matriz borda em que as celulas normais são None e as celulas Iniciais/Finais são 0 ou 1

    def declare(k):  # cria o estado s no instante k (uma nova matriz s para cada k)
        s = [[None] * (N + 2) for _ in range(N + 2)]
        for i in range(N + 2):
            for j in range(N + 2):
                if borda[i][j] is None:
                    # célula normal: variável (ganham uma incógnita por célula e por instante),
                    # ainda sem valor — é o solver que lhe dá valor mais tarde, e fica a saber que vai ser do tipo BOOL
                    s[i][j] = Bool(f"c_{k}_{i}_{j}")
                else:
                    # célula inicial/final: constante, pois o seu valor nunca muda;
                    # o 0/1 vem do gera_borda (iniciais sorteadas, finais sempre 0)
                    # e o == 1 converte-o em True/False
                    s[i][j] = BoolVal(borda[i][j] == 1)
        return s

    return (declare,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Estado inicial e estado de erro

    - **Estado inicial** — todas as células normais estão mortas, exceto as que
      têm $i,j \le 3$, que estão vivas.
    - **Estado de erro** — todas as células normais estão mortas.

    Ambos são definidos como predicados sobre um estado $s$, que devolvem uma
    fórmula do Z3, tal como o `init` da ficha 7:

    $$init(s) \equiv \bigwedge_{i,j \le 3} s_{i,j} \;\wedge \bigwedge_{\text{restantes}} \neg s_{i,j}
    \qquad\qquad
    erro(s) \equiv \neg \bigvee_{i,j=1}^{N} s_{i,j}$$
    """)
    return


@app.cell
def _(And, N, Not, Or):
    def init(s):
        condicoes = []
        for i in range(1, N + 1):
            for j in range(1, N + 1):
                if i <= 3 and j <= 3:
                    condicoes.append(s[i][j])        # tem de estar viva
                else:
                    condicoes.append(Not(s[i][j]))   # tem de estar morta
        return And(condicoes)

    def erro(s):
        vivas = []
        for i in range(1, N + 1):
            for j in range(1, N + 1):
                vivas.append(s[i][j])
        return Not(Or(vivas))    #Or: "alguma está viva"; Not: "nenhuma está viva" (todas mortas)

    return erro, init


@app.cell
def _(Solver, declare, erro, init):
    _s = declare(0)
    _solver = Solver()
    _solver.add(init(_s))
    print("init é satisfazível:", _solver.check())   # esperado: sat
    _solver.add(erro(_s))
    print("init ∧ erro:", _solver.check())            # esperado: unsat
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Vizinhos e regra B3/S23

    Duas células são vizinhas sse $\max(|i_0-i_1|, |j_0-j_1|) = 1$, ou seja, cada
    célula tem 8 vizinhos (incluindo as diagonais). Graças às células iniciais e
    finais, todas as células normais têm os 8 vizinhos dentro da matriz.

    A regra **B3/S23** define o próximo valor de uma célula $c$ com $n$ vizinhos vivos:

    - **nasce** se está morta e $n = 3$;
    - **sobrevive** se está viva e $n \in \{2, 3\}$;
    - caso contrário fica (ou passa a) morta.
    """)
    return


@app.cell
def _(And, If, Not, Or, Sum):
    def vizinhos_vivos(s, i, j):
        # os 8 vizinhos da célula (i, j); a própria célula não conta
        vizinhos = [
            s[i-1][j-1], s[i-1][j], s[i-1][j+1],   # linha de cima
            s[i][j-1],              s[i][j+1],     # esquerda e direita
            s[i+1][j-1], s[i+1][j], s[i+1][j+1],   # linha de baixo
        ]
        # converte cada vizinho em 1 (vivo) ou 0 (morto) e soma
        numeros = []
        for v in vizinhos:
            numeros.append(If(v, 1, 0))
        return Sum(numeros)

    def regra_B3S23(s, i, j):
        viva = s[i][j]                    # a célula está viva agora?
        n = vizinhos_vivos(s, i, j)       # quantos vizinhos vivos tem?

        nasce = And(Not(viva), n == 3)            # B3: morta e com 3 vizinhos
        sobrevive = And(viva, Or(n == 2, n == 3)) # S23: viva e com 2 ou 3 vizinhos

        return Or(nasce, sobrevive)       # no próximo instante fica viva se nascer ou sobreviver

    return regra_B3S23, vizinhos_vivos


@app.cell
def _(Solver, declare, init, regra_B3S23, vizinhos_vivos):
    _s = declare(0)
    _solver = Solver()
    _solver.add(init(_s)) # exige que o estado _s seja o inicial, ou seja, quadrado 3×3 no canto, com 9 celulas vivas
    _solver.check()       # o solver procura valores que cumpram isso
    _m = _solver.model()  # o modelo: os valores que ele encontrou

    for (_i, _j) in [(2, 2), (3, 3), (4, 2), (2, 4), (10, 10)]:
        print((_i, _j),
              "| atual:", _m.eval(_s[_i][_j]),
              "| vizinhos vivos:", _m.eval(vizinhos_vivos(_s, _i, _j)),
              "| próximo:", _m.eval(regra_B3S23(_s, _i, _j)))
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Transição síncrona

    Em cada transição **todas** as células normais transitam simultaneamente: o
    valor de cada célula no estado seguinte $t$ é dado pela regra B3/S23 aplicada
    ao estado atual $s$:

    $$trans_{sinc}(s, t) \equiv \bigwedge_{i,j=1}^{N} \big(t_{i,j} = regra(s, i, j)\big)$$

    Como cada célula tem um único valor seguinte possível, esta transição é
    **determinista**: cada estado tem exatamente um sucessor.
    """)
    return


@app.cell
def _(And, N, regra_B3S23):
    def trans_sincrono(s, t):
        condicoes = []
        for i in range(1, N + 1):
            for j in range(1, N + 1):
                # a célula (i,j) no estado seguinte tem o valor que a regra
                # calcula a partir do estado atual
                condicoes.append(t[i][j] == regra_B3S23(s, i, j))
        return And(condicoes)

    return (trans_sincrono,)


@app.cell
def _(N, borda, is_true):
    def mostra_estado(m, s):
        # desenha a grelha completa (N+2)x(N+2):
        #   células normais:         ■ viva   . morta
        #   células iniciais/finais: + viva   - morta
        linhas = []
        for i in range(N + 2):
            linha = ""
            for j in range(N + 2):
                if borda[i][j] is None:
                    # célula normal: o valor vem do modelo encontrado pelo solver
                    if is_true(m.eval(s[i][j])):
                        linha += "■ "
                    else:
                        linha += ". "
                else:
                    # célula inicial/final: o valor é a constante da borda
                    if borda[i][j] == 1:
                        linha += "+ "
                    else:
                        linha += "- "
            linhas.append(linha)
        return "\n".join(linhas)

    return (mostra_estado,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Transição assíncrona

    Em cada transição **uma e só uma** célula normal transita: existe uma célula
    $(a,b)$ que aplica a regra B3/S23, e todas as outras mantêm o seu valor:

    $$trans_{assinc}(s, t) \equiv \bigvee_{a,b=1}^{N} \Big( t_{a,b} = regra(s,a,b) \;\wedge
    \bigwedge_{(i,j) \neq (a,b)} t_{i,j} = s_{i,j} \Big)$$

    A escolha da célula é feita pelo solver, o que torna esta transição
    **não-determinista**: um estado pode ter vários sucessores.

    Interpretamos "transitar" como *aplicar a regra*: se a regra mantiver o valor
    da célula escolhida, o estado seguinte é igual ao atual. Assim todos os estados
    têm pelo menos um sucessor, como é habitual exigir num sistema de transição.
    """)
    return


@app.cell
def _(And, N, Or, regra_B3S23):
    def trans_assincrono(s, t):
        #lista todas as opções de celulas (a,b) que podem ser escolhidas
        opcoes = []
        for a in range(1, N + 1):
            for b in range(1, N + 1):
                #condicoes para a opcao escolhida
                condicoes = []
                for i in range(1, N + 1):
                    for j in range(1, N + 1):
                        if i == a and j == b:
                            # a célula escolhida aplica a regra
                            condicoes.append(t[i][j] == regra_B3S23(s, i, j))
                        else:
                            # todas as outras mantêm o valor
                            condicoes.append(t[i][j] == s[i][j])
                # juntas as condições: "(a,b) aplica a regra as outras ficam iguais"
                opcoes.append(And(condicoes))
        # basta que uma das opções se verifique, para o solver a escolher
        return Or(opcoes)

    return (trans_assincrono,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Seleção da relação de transição

    A função `trans` escolhe a relação de transição de acordo com o parâmetro
    `SINCRONO`, como pedido no enunciado: `True` para a transição síncrona,
    `False` para a assíncrona. As funções seguintes (traços e verificação das
    propriedades) usam sempre `trans`, pelo que basta mudar o parâmetro para
    trocar de interpretação.
    """)
    return


@app.cell
def _(SINCRONO, trans_assincrono, trans_sincrono):
    def trans(s, t):
        # escolhe a relação de transição de acordo com o parâmetro SINCRONO
        if SINCRONO:
            return trans_sincrono(s, t)     # todas as células transitam ao mesmo tempo
        else:
            return trans_assincrono(s, t)   # uma e só uma célula transita

    return (trans,)


@app.cell
def _(N, Solver, declare, init, is_true, mostra_estado, sat, trans):
    # Teste: gera um traço de execução com _K estados, a partir do estado inicial,
    # usando a transição escolhida pelo parâmetro SINCRONO

    _K = 4   # número de estados do traço
    _estados = [declare(k) for k in range(_K)]   # cria _K cópias do estado com o declare

    _solver = Solver()
    _solver.add(init(_estados[0]))   # o primeiro estado tem de ser o inicial

    # liga os estados uns aos outros com transições: se há _K estados existem _K-1 ligações
    for _k in range(_K - 1):
        _solver.add(trans(_estados[_k], _estados[_k + 1]))

    # pede ao solver valores para todas as incógnitas que cumpram as condições acima
    #check(), o solver procura valores para todas as incógnitas dos estados 1, 2 e 3 de forma a que todas as condições sejam verdadeiras
    if _solver.check() == sat:
        _m = _solver.model()   # o modelo: os valores encontrados 
        for _k in range(_K):
            print(f"Estado {_k}:")
            print(mostra_estado(_m, _estados[_k]))
            if _k > 0:
                # conta quantas células normais mudaram em relação ao estado anterior
                _mudaram = 0
                for _i in range(1, N + 1):
                    for _j in range(1, N + 1):
                        _agora = is_true(_m.eval(_estados[_k][_i][_j]))
                        _antes = is_true(_m.eval(_estados[_k - 1][_i][_j]))
                        if _agora != _antes:
                            _mudaram += 1
                print("células que mudaram:", _mudaram)
            print()
    else:
        # unsat: não existe nenhuma execução com _K estados
        print("Nenhum traço encontrado")
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    No estado 1 o centro do bloco morre e nascem células à volta,
    como previsto no teste da regra. Junto à margem esquerda nascem células porque
    têm células iniciais vivas como vizinhas. No modo assíncrono muda no máximo uma
    célula por passo.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Propriedade P1 — nunca se alcança o estado de erro

    A propriedade é um invariante (propriedade de **segurança**):
    $$G\,\neg erro$$

    Usamos *bounded model checking* como na ficha 7: para tamanhos
    $k = 1, 2, \dots, K$ procuramos um traço com $k$ estados que comece no estado
    inicial, respeite a relação de transição e cujo último estado seja de erro.
    O primeiro traço encontrado é um contra-exemplo **mínimo**. Se nenhum for
    encontrado, a propriedade é válida nos primeiros $K$ estados de execução
    (o que não prova que seja válida sempre — para isso usaremos *k-indução*).
    """)
    return


@app.cell
def _(Not, Solver, erro, mostra_estado, sat):
    def bmc_always(declare, init, trans, inv, K):
        # tenta encontrar um contra-exemplo com k = 1, 2, ..., K estados
        for k in range(1, K + 1):
            estados = [declare(i) for i in range(k)]   # k cópias do estado

            solver = Solver()
            solver.add(init(estados[0]))                # começa no estado inicial

            # liga os estados com transições (k estados, k-1 ligações)
            for i in range(k - 1):
                solver.add(trans(estados[i], estados[i + 1]))

            # o invariante falha no último estado
            solver.add(Not(inv(estados[-1])))

            if solver.check() == sat:
                # encontrou um contra-exemplo: mostra-o
                m = solver.model()
                print(f"Contra-exemplo encontrado com {k} estados:")
                for i in range(k):
                    print(f"Estado {i}:")
                    print(mostra_estado(m, estados[i]))
                    print()
                return False

        print(f"Nenhum contra-exemplo encontrado com até {K} estados")
        return True


    def nao_erro(s):
        # o invariante da P1: o estado não é de erro (há pelo menos uma célula viva)
        return Not(erro(s))

    return bmc_always, nao_erro


@app.cell
def _(SINCRONO, bmc_always, declare, init, nao_erro, time, trans):
    # verifica a P1 com BMC até _K estados e mede o tempo
    _K = 10
    _inicio = time.time()
    _resultado = bmc_always(declare, init, trans, nao_erro, _K)
    print(f"Resultado: {_resultado}  (modo {'síncrono' if SINCRONO else 'assíncrono'})")
    print(f"Tempo: {time.time() - _inicio:.2f} s")
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    **Resultados (N = 17, SEED = 42).**

    - **Síncrono:** nenhum contra-exemplo até $K = 10$ (≈6 s). A transição é
      determinista, logo há uma única execução; o BMC não encontrou estados de erro
      nos primeiros $K$ estados. A prova é feita com *k-indução* (ver mais abaixo).
    - **Assíncrono:** contra-exemplo com 10 estados (≈121 s). O solver escolhe, em
      cada passo, uma célula do bloco inicial que morre, nunca as que nasceriam junto
      à margem. Como o bloco tem 9 células e só muda uma por transição, são precisos
      pelo menos 9 passos: o contra-exemplo é mínimo.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### Prova da P1 por k-indução (modo síncrono)

    O BMC só garante a propriedade nos primeiros $K$ estados. Para a provar em
    qualquer execução usamos **k-indução** (ficha 8), que verifica:

    - **caso base** — nos primeiros $k$ estados a partir do estado inicial o
      invariante nunca falha;
    - **passo indutivo** — para quaisquer $k$ estados consecutivos ligados por
      transições onde o invariante vale, o invariante vale também no estado seguinte.

    Ambas as condições são testadas procurando contra-exemplos com o solver. No modo
    assíncrono a P1 já foi refutada pelo BMC, pelo que a k-indução só se aplica ao
    modo síncrono.
    """)
    return


@app.cell
def _(Not, Or, Solver, sat):
    def kinducao_always(declare, init, trans, inv, k):
        # caso base: k estados a partir do init, e o invariante falha em algum deles
        estados = [declare(i) for i in range(k)]
        solver = Solver()
        solver.add(init(estados[0]))
        for i in range(k - 1):
            solver.add(trans(estados[i], estados[i + 1]))
        solver.add(Or([Not(inv(e)) for e in estados]))
        if solver.check() == sat:
            print(f"k = {k}: falha no caso base (a propriedade é falsa)")
            return False

        # passo indutivo: k+1 estados quaisquer ligados por transições,
        # o invariante vale nos k primeiros e falha no último
        estados = [declare(i) for i in range(k + 1)]
        solver = Solver()
        for i in range(k):
            solver.add(trans(estados[i], estados[i + 1]))
        for i in range(k):
            solver.add(inv(estados[i]))
        solver.add(Not(inv(estados[k])))
        if solver.check() == sat:
            print(f"k = {k}: falha no passo indutivo")
            return False

        print(f"k = {k}: propriedade provada por k-indução")
        return True

    return (kinducao_always,)


@app.cell
def _(SINCRONO, declare, init, kinducao_always, nao_erro, time, trans):
    # tenta provar a P1 (invariante nao_erro) por k-indução, para k = 1, ..., 6
    if SINCRONO:
        for _k in range(1, 7):
            _inicio = time.time()
            _ok = kinducao_always(declare, init, trans, nao_erro, _k)
            print(f"   tempo: {time.time() - _inicio:.2f} s")
            if _ok:
                break
    else:
        print("No modo assíncrono a P1 é falsa (contra-exemplo do BMC).")
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    O passo indutivo falha porque o solver encontra estados **não alcançáveis** a
    partir do estado inicial (por exemplo, poucas células vivas isoladas que morrem
    no passo seguinte). É preciso um invariante **mais forte**.

    Como a transição síncrona é determinista, a execução é única e, a partir de certo
    estado, repete-se. Calculamos com o solver a lista dos estados alcançáveis
    $s_0, \dots, s_m$ (até à primeira repetição) e usamos o invariante
    $$alcancavel(s) \equiv \bigvee_{i=0}^{m} (s = s_i)$$
    que é indutivo (o sucessor de cada $s_i$ está na lista) e mais forte que
    $\neg erro$ (nenhum $s_i$ tem todas as células mortas).
    """)
    return


@app.cell
def _(And, BoolVal, N, Or, Solver, declare, init, is_true, trans):
    def estados_alcancaveis(L):
        # gera a execução síncrona com L estados e devolve os estados distintos,
        # até à primeira repetição, como matrizes de True/False
        estados = [declare(i) for i in range(L)]
        solver = Solver()
        solver.add(init(estados[0]))
        for i in range(L - 1):
            solver.add(trans(estados[i], estados[i + 1]))
        solver.check()
        m = solver.model()
        lista = []
        for e in estados:
            valores = tuple(tuple(is_true(m.eval(e[i][j])) for j in range(1, N + 1))
                            for i in range(1, N + 1))
            if valores in lista:      # o estado repete-se: a execução entrou em ciclo
                break
            lista.append(valores)
        return lista


    def faz_invariante(lista):
        # constrói o predicado "o estado s é um dos estados da lista"
        def alcancavel(s):
            opcoes = []
            for v in lista:
                iguais = []
                for i in range(1, N + 1):
                    for j in range(1, N + 1):
                        iguais.append(s[i][j] == BoolVal(v[i - 1][j - 1]))
                opcoes.append(And(iguais))
            return Or(opcoes)
        return alcancavel

    return estados_alcancaveis, faz_invariante


@app.cell
def _(
    SINCRONO,
    Solver,
    declare,
    erro,
    estados_alcancaveis,
    faz_invariante,
    init,
    kinducao_always,
    time,
    trans,
):
    if SINCRONO:
        _L = 50   # número máximo de estados a gerar para encontrar o ciclo
        _lista = estados_alcancaveis(_L)
        print("estados alcançáveis distintos:", len(_lista))
        if len(_lista) == _L:
            print(f"aviso: a execução não se repetiu nos primeiros {_L} estados; a lista pode estar incompleta")
        _alcancavel = faz_invariante(_lista)

        # 1) o invariante é mais forte que nao_erro: nenhum estado alcançável é de erro
        _s = declare(0)
        _solver = Solver()
        _solver.add(_alcancavel(_s), erro(_s))
        print("alcancavel ∧ erro:", _solver.check(), "(esperado: unsat)")

        # 2) o invariante prova-se por k-indução com k = 1
        _inicio = time.time()
        kinducao_always(declare, init, trans, _alcancavel, 1)
        print(f"   tempo: {time.time() - _inicio:.2f} s")
    else:
        print("No modo assíncrono a P1 é falsa (contra-exemplo do BMC).")
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    **Resultado.** Com o invariante $\neg erro$ o passo indutivo falha (para os
    valores de $k$ testados), por causa de estados não alcançáveis. Com o invariante
    mais forte $alcancavel$ (6 estados distintos) a k-indução prova a propriedade
    com $k = 1$, e o solver confirma que $alcancavel \wedge erro$ é insatisfazível.
    Logo, **no modo síncrono a P1 é válida**: nunca se alcança o estado de erro.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Propriedade P2 — nenhuma célula fica permanentemente morta ou viva

    Para cada célula normal $c$, a propriedade exige que $c$ volte sempre a estar
    viva e volte sempre a estar morta (propriedade de **animação**):

    $$\bigwedge_{c}\; \big(G\,F\,c \;\wedge\; G\,F\,\neg c\big)$$

    Um contra-exemplo tem de ser uma execução **infinita** em que alguma célula
    fica constante a partir de certo momento. Procuramos um
    **laço**: um traço com $k$ estados $s_0, \dots, s_{k-1}$, que começa no estado
    inicial, em que existe uma transição de $s_{k-1}$ para algum $s_l$ ($0 \le l < k$),
    e em que existe uma célula com o mesmo valor em todos os estados do ciclo
    $s_l, \dots, s_{k-1}$. Como o ciclo se repete indefinidamente, essa célula fica
    com esse valor para sempre.
    """)
    return


@app.cell
def _(And, N, Or, Solver, is_true, mostra_estado, sat):
    def constante_no_ciclo(estados, l, i, j):
        # a célula (i, j) tem o mesmo valor em todos os estados do ciclo (de l até ao último)
        iguais = []
        for m in range(l, len(estados)):
            iguais.append(estados[m][i][j] == estados[l][i][j])
        return And(iguais)


    def bmc_p2(declare, init, trans, K):
        # tenta encontrar um laço com k = 1, 2, ..., K estados
        for k in range(1, K + 1):
            estados = [declare(i) for i in range(k)]

            solver = Solver()
            solver.add(init(estados[0]))                  # começa no estado inicial
            for i in range(k - 1):
                solver.add(trans(estados[i], estados[i + 1]))   # transições do traço

            # para cada estado l para onde o último pode voltar:
            opcoes = []
            for l in range(k):
                volta = trans(estados[-1], estados[l])     # o último estado volta ao estado l
                celulas = []
                for i in range(1, N + 1):
                    for j in range(1, N + 1):
                        celulas.append(constante_no_ciclo(estados, l, i, j))
                # "volta ao estado l E alguma célula é constante no ciclo"
                opcoes.append(And(volta, Or(celulas)))

            # o solver escolhe o l e a célula
            solver.add(Or(opcoes))

            if solver.check() == sat:
                m = solver.model()
                print(f"Contra-exemplo encontrado com {k} estados:")
                for e in range(k):
                    print(f"Estado {e}:")
                    print(mostra_estado(m, estados[e]))
                    print()

                # descobrir qual foi o l e a célula escolhidos pelo solver
                for l in range(k):
                    if is_true(m.eval(trans(estados[-1], estados[l]))):
                        for i in range(1, N + 1):
                            for j in range(1, N + 1):
                                if is_true(m.eval(constante_no_ciclo(estados, l, i, j))):
                                    valor = "viva" if is_true(m.eval(estados[l][i][j])) else "morta"
                                    print(f"Laço: do estado {k-1} volta ao estado {l}")
                                    print(f"A célula ({i},{j}) fica permanentemente {valor}")
                                    return False
                return False

        print(f"Nenhum contra-exemplo encontrado com até {K} estados")
        return True

    return (bmc_p2,)


@app.cell
def _(SINCRONO, bmc_p2, declare, init, time, trans):
    # verifica a P2 com BMC até _K estados e mede o tempo
    _K = 10
    _inicio = time.time()
    _resultado = bmc_p2(declare, init, trans, _K)
    print(f"Resultado: {_resultado}  (modo {'síncrono' if SINCRONO else 'assíncrono'})")
    print(f"Tempo: {time.time() - _inicio:.2f} s")
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    - No síncrono, o contra-exemplo é inevitável. A execução é única e o sistema estabiliza mesmo no estado 5. A P2 falha por causa da dinâmica do jogo.

    - No assíncrono, contra-exemplo com 1 estado (laço do estado 0 para si próprio,
      ≈2.5 s): o solver escolhe sempre uma célula cujo valor a regra mantém, pelo que
      o estado nunca muda. A célula $(1,1)$ fica permanentemente viva, embora morresse
      se fosse escolhida (tem 6 vizinhos vivos). A P2 falha por falta de justiça
      (*fairness*) na escolha da célula, e não por causa da regra.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Eficiência e escalabilidade

    Tempos medidos (SEED = 42), mudando o parâmetro `N`:

    | N  | Modo       | P1: BMC ($K=10$) | P1: k-indução ($alcancavel$) | P2: BMC com laço |
    |----|------------|------------------|------------------------------|------------------|
    | 17 | síncrono   | 6 s — sem contra-exemplo | 0.5 s — provada | 6 s — contra-exemplo |
    | 20 | síncrono   | 8.6 s — sem contra-exemplo | 1.5 s — não provada | 20 s — sem contra-exemplo |
    | 17 | assíncrono | 121 s — contra-exemplo | — | 2.5 s — contra-exemplo |

    - O modo assíncrono é muito mais lento porque a sua transição tem $N^4$
      condições por passo, contra $N^2$ no síncrono.
    - Com $N = 20$ a borda é diferente e a execução não se repete nos primeiros 50
      estados, pelo que a k-indução e o BMC da P2 não chegam a um resultado dentro
      dos limites usados. Os métodos limitados (*bounded*) dependem do limite
      escolhido.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Conclusão

    | Propriedade | Síncrono | Assíncrono |
    |---|---|---|
    | **P1** — nunca se alcança o erro | válida (k-indução) | falsa (contra-exemplo com 10 estados) |
    | **P2** — nenhuma célula permanentemente constante | falsa (estado estável) | falsa (laço de 1 estado) |

    Resultados para $N = 17$ e `SEED = 42`. A diferença entre os modos vem do
    não-determinismo da transição assíncrona: o solver pode escolher a célula que
    transita da forma mais desfavorável.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Diálogo com ferramentas LLM

    O desenvolvimento deste trabalho foi apoiado por um assistente de IA (Claude).
    A conversa, com as dúvidas colocadas, o código revisto e as decisões de
    modelação discutidas, está disponível em: https://claude.ai/share/a9a26b0b-5df8-4c50-afe8-43780ef20dc5
    """)
    return


if __name__ == "__main__":
    app.run()
