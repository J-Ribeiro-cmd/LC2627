import marimo

__generated_with = "0.25.0"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Multiplicação de inteiros com BitVecs: modelação como SFOTS e verificação por $k$-indução

    ## O problema

    O ponto de partida é um programa imperativo que calcula o produto de dois inteiros não negativos `a` e `b`, trabalhando com apenas $n$ bits de precisão:

    ```python
    assert a >= 0 and b >= 0
    x, y, z = a, b, 0
    while not y == 0:
        if even(y):
            x, y, z = x << 1, y >> 1, z
        else:
            x, y, z = x, y - 1, z + x
    # no final deve ser z == a*b
    ```

    O mesmo comportamento pode ser descrito pelo *Control Flow Automaton* (CFA):

    Cada nodo do grafo é uma ação sobre as variáveis, e cada ramo passa o resultado de um nodo para o seguinte, desde que a guarda desse ramo seja verdadeira. Há um pormenor que o diagrama mostra e o código esconde: as operações `x << 1` (no nodo `left`) e `z + x` (no nodo `right`) podem dar *overflow*.

    ## O que se pede

    1. Construir um SFOTS, com BitVecs de tamanho $n$, que descreva o comportamento do autómato: as variáveis, o estado inicial, a relação de transição e o estado de erro.
    2. Verificar por $k$-indução se $x \cdot y + z = a \cdot b$ é um invariante.
    3. Acrescentando ao estado inicial a condição $a < 2^{n/2} \land b < 2^{n/2}$, provar por $k$-indução que o estado de erro nunca é alcançado.
    4. Provar que o programa termina, sejam quais forem $a$ e $b$.

    ## Ferramentas

    Usámos o Z3 através da sua API de Python (`z3py`). O código segue a organização da ficha de *Bounded Model Checking* (`declare`, `init`, `trans`, `gera_traco`), mas adaptado do pySMT para o z3py. Um pormenor prático: no Marimo não dá para fazer `from z3 import *`, por isso importámos o módulo com `import z3` e escrevemos sempre o prefixo `z3.`.
    """)
    return


@app.cell
def _():
    import marimo as mo
    import z3

    return mo, z3


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # 1. Construção do SFOTS

    Um SFOTS (*Symbolic First-Order Transition System*) descreve um sistema de transição só com fórmulas lógicas: os estados iniciais, a relação de transição e os estados de erro são todos predicados sobre as variáveis de estado. Comparado com os FOTS da ficha, a novidade é o predicado de erro, que descreve os estados a que nunca queremos chegar.

    Seguindo a sugestão do professor, o modelo é uma classe, `Multiplicacao`. A classe guarda o $n$, e todos os métodos (`declare`, `init`, `trans`, `error` e as propriedades) vão buscá-lo a `self.n`. Desta forma o mesmo código serve para qualquer número de bits: basta criar `Multiplicacao(4)`, `Multiplicacao(8)`, e assim por diante. Como os métodos de um objeto se podem passar diretamente como argumentos, as funções de verificação ficaram fora da classe e são genéricas, tal como na ficha.

    Para o relatório ficar mais fácil de seguir, escrevemos cada método numa célula própria, logo a seguir à explicação correspondente. No fim desta secção há uma célula que junta todos os métodos na classe. As propriedades usadas nas alíneas 2 a 4 também são métodos da classe, mas aparecem nas secções onde são explicadas.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1.1 Variáveis de estado

    Segundo o enunciado, o estado é formado pelo identificador do nodo e pelo valor das variáveis à entrada desse nodo. Ficamos então com seis variáveis:

    | Variável | Tipo | Significado |
    |---|---|---|
    | `pc` | inteiro | nodo atual do autómato |
    | `x`, `y`, `z` | BitVec de $n$ bits | variáveis do programa |
    | `a`, `b` | BitVec de $n$ bits | inputs do programa |

    Vale a pena explicar algumas escolhas.

    O `pc` é um inteiro, e demos um nome a cada valor: `INIT = 0`, `SKIP = 1`, `LEFT = 2`, `RIGHT = 3`, `ERROR = 4` e `STOP = 5`. Não precisámos de limitar o `pc` a estes valores, porque cada seta da relação de transição fixa, com igualdades, o nodo de origem e o de destino; o solver nunca consegue usar um `pc` que não seja um nodo. O dicionário `NOMES` só existe para os traços mostrarem o nome do nodo em vez do número.

    Usámos um único estado de erro. O diagrama tem duas caixas `error`, mas isso é só arrumação do desenho: as duas querem dizer o mesmo, que houve *overflow*. Assim, a propriedade de segurança fica simplesmente $pc \neq ERROR$. Se quisermos saber que operação falhou, basta olhar para o estado anterior: `left` (o shift) ou `right` (a soma).

    `a` e `b` também fazem parte do estado. Nunca mudam, mas precisamos deles no invariante ($a \cdot b$) e no estado inicial. Cada estado tem a sua cópia, e a relação de transição obriga-as a ficarem iguais. Declarámo-los como variáveis do solver, e não como parâmetros, para que as provas valham para todos os inputs.

    O $n$, pelo contrário, não é uma variável de estado. É um parâmetro do modelo, um inteiro de Python que se fixa ao criar o objeto e que define o tamanho dos BitVecs. É isso que o construtor guarda, juntamente com as constantes dos nodos e o parâmetro opcional `restrito`, que junta ao estado inicial a condição da alínea 3 (assim não foi preciso ter duas versões da classe).

    Esta função vai ser o `__init__` da classe. Chamámos-lhe `construtor` porque, fora de uma classe, um nome como `__init__` seria confuso.
    """)
    return


@app.function
def construtor(self, n, restrito=False):
    self.n = n
    self.restrito = restrito

    self.INIT = 0
    self.SKIP = 1
    self.LEFT = 2
    self.RIGHT = 3
    self.ERROR = 4
    self.STOP = 5

    self.NOMES = {
            self.INIT: 'init',
            self.SKIP: 'skip',
            self.LEFT: 'left',
            self.RIGHT: 'right',
            self.ERROR: 'error',
            self.STOP: 'stop',
        }


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    O método `declare(i)` cria a $i$-ésima cópia das variáveis. O índice faz parte do nome de cada uma (`x0`, `x1`, …) porque o Z3 identifica as variáveis pelo nome: duas variáveis com o mesmo nome seriam, para ele, a mesma.
    """)
    return


@app.cell
def _(z3):
    def declare(self, i):
        state = {}
        state['pc'] = z3.Int('pc' + str(i))
        state['x'] = z3.BitVec('x' + str(i), self.n)
        state['y'] = z3.BitVec('y' + str(i), self.n)
        state['z'] = z3.BitVec('z' + str(i), self.n)
        state['a'] = z3.BitVec('a' + str(i), self.n)
        state['b'] = z3.BitVec('b' + str(i), self.n)
        return state

    return (declare,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1.2 Leitura dos BitVecs: sem sinal

    No Z3, o mesmo padrão de bits pode ser lido com ou sem sinal. Com 4 bits, por exemplo, `1111` vale 15 sem sinal e $-1$ com sinal. As operações `+`, `-`, `*` e `<<` dão os mesmos bits nas duas leituras, mas o mesmo não acontece com as comparações, a divisão e o shift para a direita. É por isso que o Z3 tem versões sem sinal destas operações: `ULT`, `ULE`, `UGT`, `UGE`, `UDiv`, `URem` e `LShR`.

    Decidimos ler todos os BitVecs **sem sinal**, por duas razões. A primeira é que os inputs do programa são não negativos. A segunda é que a alínea 3 só faz sentido assim: com $n = 8$, a condição $a, b < 2^4 = 16$ deixa passar $a = b = 15$, e $15 \times 15 = 225$. Este valor cabe em 8 bits sem sinal (o máximo é 255), mas não com sinal (o máximo é 127). Com sinal, a propriedade da alínea 3 seria simplesmente falsa.

    Esta escolha tem algumas consequências:

    - A pré-condição $a \geq 0 \land b \geq 0$ passa a ser sempre verdadeira, porque todos os valores estão entre $0$ e $2^n - 1$. Mesmo assim, deixámo-la no `init`, escrita com `UGE`, para o modelo ficar fiel ao programa original.
    - Usamos sempre as operações sem sinal: `ULT`/`UGE` para comparar e `LShR` para dividir por 2. Em z3py, o `>>` é o shift aritmético, que replica o bit mais alto. Com 4 bits, `1010 >> 1` dá `1101` (13), ao passo que `LShR` dá `0101` (5), que é o resultado certo de $10 / 2$.
    - *Overflow* passa a querer dizer que o resultado verdadeiro não cabe em $n$ bits (numa ALU, isto corresponde ao bit de *carry*).

    ## 1.3 Estado inicial

    O estado inicial está no nodo `init`, com os valores que as variáveis têm **à entrada** do nodo, tal como diz o enunciado. Por isso não pusemos nenhuma restrição em `x`, `y` e `z`: a atribuição `x, y, z ← a, b, 0` só acontece na transição `init → skip`, da mesma forma que todas as ações são aplicadas nas setas que saem do respetivo nodo. `a` e `b` também ficam livres, para o solver considerar todos os inputs possíveis.

    Quando `restrito=True`, o estado inicial ganha ainda a condição $a < 2^{n/2} \land b < 2^{n/2}$, escrita com `ULT` (comparação sem sinal). O limite é calculado como `2 ** (self.n // 2)`. Nos testes usámos sempre $n$ par. Com $n$ ímpar, a divisão inteira dá uma restrição um pouco mais apertada do que o necessário, mas que continua a garantir a segurança.
    """)
    return


@app.cell
def _(z3):
    def init(self, s):
        cond = [
            s['pc'] == self.INIT,
            z3.UGE(s['a'], 0),   # a >= 0, trivial sem sinal
            z3.UGE(s['b'], 0),   # b >= 0, trivial sem sinal
        ]
        if self.restrito:
            limite = 2 ** (self.n // 2)
            cond.append(z3.ULT(s['a'], limite))
            cond.append(z3.ULT(s['b'], limite))
        return z3.And(cond)

    return (init,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1.4 Deteção de *overflow*

    No Z3, `x << 1` e `z + x` nunca dão erro, porque o resultado é sempre calculado módulo $2^n$. Por isso tivemos de escrever à mão a condição de *overflow* de cada operação.

    **O shift `x << 1` (nodo `left`).** Duplicar `x` empurra todos os bits uma casa para a esquerda, e o bit mais alto (posição $n-1$) perde-se. Há *overflow* se esse bit for 1:

    $$\text{overflow\_shift}(x) \equiv x[n-1] = 1$$

    Em código fica `z3.Extract(n-1, n-1, x) == 1`; as posições contam-se da direita para a esquerda, a começar em 0. Por exemplo, com 4 bits, `1011 << 1 = 0110`, ou seja 6 quando devia dar 22.
    """)
    return


@app.cell
def _(z3):
    def overflow_shift(self, x):
        # x << 1 perde o bit mais alto se ele for 1
        return z3.Extract(self.n - 1, self.n - 1, x) == 1

    return (overflow_shift,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    **A soma `z + x` (nodo `right`).** Quando há *carry*, o resultado truncado é $z + x - 2^n$, e como $x < 2^n$ este valor fica abaixo de $z$. Quando não há, $z + x \geq z$. Logo:

    $$\text{overflow\_soma}(z, x) \equiv z + x <_u z$$

    Em código fica `z3.ULT(z + x, z)`. Com 4 bits, por exemplo, $12 + 6 = 18$, que é guardado como $2$, e $2 < 12$.

    As outras operações não dão *overflow*: $y / 2$ só diminui o valor, e $y - 1$ só é feito no nodo `right`, onde $y$ é ímpar e portanto $y \geq 1$.
    """)
    return


@app.cell
def _(z3):
    def overflow_soma(self, z, x):
        # z + x deu a volta se o resultado ficou menor que z
        return z3.ULT(z + x, z)

    return (overflow_soma,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1.5 Relação de transição

    A relação de transição é um `Or` com um `And` por cada seta do diagrama. Cada `And` diz quatro coisas: de que nodo se parte, qual é a guarda, para que nodo se vai e que valores têm as variáveis no estado seguinte.

    As variáveis que não mudam também têm de ser escritas: se não disséssemos que ficam iguais, o solver podia dar-lhes qualquer valor. Para não repetir sempre as mesmas igualdades, criámos o método auxiliar `iguais(s, p, mudam)`, que gera $v' = v$ para todas as variáveis que não estão em `mudam`. Preferimos indicar as que mudam, e não as que ficam iguais, porque assim uma variável nova no estado fica automaticamente igual em todas as setas.
    """)
    return


@app.cell
def _(z3):
    def iguais(self, s, p, mudam=()):
        assert all(v in s for v in mudam), f"nome desconhecido em {mudam}"
        # todas as variáveis que NÃO estão em "mudam" ficam iguais
        return z3.And([p[v] == s[v] for v in s if v not in mudam])

    return (iguais,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Com o `iguais`, a relação de transição fica assim:

    | Seta | Guarda | Variáveis que mudam |
    |---|---|---|
    | `init → skip` | — | $x' = a$, $y' = b$, $z' = 0$ |
    | `skip → stop` | $y = 0$ | nenhuma |
    | `skip → left` | $y \neq 0 \land y$ par | nenhuma |
    | `skip → right` | $y \neq 0 \land y$ ímpar | nenhuma |
    | `left → skip` | sem *overflow* no shift | $x' = x \ll 1$, $y' = y / 2$ |
    | `left → error` | *overflow* no shift | nenhuma |
    | `right → skip` | sem *overflow* na soma | $y' = y - 1$, $z' = z + x$ |
    | `right → error` | *overflow* na soma | nenhuma |
    | `stop → stop` | — | nenhuma |
    | `error → error` | — | nenhuma |

    As ações são aplicadas na seta que sai do nodo. Ou seja, um estado com `pc = LEFT` ainda tem o `x` por duplicar, e é o estado seguinte (em `skip`) que já tem os valores atualizados.

    Para testar se $y$ é par usamos `(y & 1) == 0`: o `&` bit a bit fica só com o último bit, que é 0 nos números pares. Com estas guardas, as três setas que saem de `skip` cobrem todos os casos sem se sobreporem.

    Os estados `stop` e `error` têm uma transição para eles próprios. Fizemos isto para todos os estados terem sucessor: sem estes lacetes, um traço que chegasse a um destes estados antes do fim não podia ser completado, e essas execuções ficavam invisíveis para o solver.

    Por fim, o enunciado diz que, quando a ligação para o erro é possível, ela tem prioridade. Por isso as setas `left → skip` e `right → skip` exigem que **não** haja *overflow*, e as duas setas que saem de cada um destes nodos nunca estão ativas ao mesmo tempo.

    Ao todo a relação tem 10 casos: as 8 setas do diagrama e os 2 lacetes.
    """)
    return


@app.cell
def _(z3):
    def trans(self, s, p):
        init_skip = z3.And(
            s['pc'] == self.INIT,
            p['pc'] == self.SKIP,
            p['x'] == s['a'],
            p['y'] == s['b'],
            p['z'] == 0,
            self.iguais(s, p, ('pc', 'x', 'y', 'z')),
        )
        skip_stop = z3.And(
            s['pc'] == self.SKIP,
            s['y'] == 0,
            p['pc'] == self.STOP,
            self.iguais(s, p, ('pc',)),
        )
        skip_left = z3.And(
            s['pc'] == self.SKIP,
            s['y'] != 0,
            (s['y'] & 1) == 0,
            p['pc'] == self.LEFT,
            self.iguais(s, p, ('pc',)),
        )
        skip_right = z3.And(
            s['pc'] == self.SKIP,
            s['y'] != 0,
            (s['y'] & 1) == 1,
            p['pc'] == self.RIGHT,
            self.iguais(s, p, ('pc',)),
        )
        left_skip = z3.And(
            s['pc'] == self.LEFT,
            z3.Not(self.overflow_shift(s['x'])),
            p['pc'] == self.SKIP,
            p['x'] == s['x'] << 1,
            p['y'] == z3.LShR(s['y'], 1),
            self.iguais(s, p, ('pc', 'x', 'y')),
        )
        left_error = z3.And(
            s['pc'] == self.LEFT,
            self.overflow_shift(s['x']),
            p['pc'] == self.ERROR,
            self.iguais(s, p, ('pc',)),
        )
        right_skip = z3.And(
            s['pc'] == self.RIGHT,
            z3.Not(self.overflow_soma(s['z'], s['x'])),
            p['pc'] == self.SKIP,
            p['y'] == s['y'] - 1,
            p['z'] == s['z'] + s['x'],
            self.iguais(s, p, ('pc', 'y', 'z')),
        )
        right_error = z3.And(
            s['pc'] == self.RIGHT,
            self.overflow_soma(s['z'], s['x']),
            p['pc'] == self.ERROR,
            self.iguais(s, p, ('pc',)),
        )
        stop_stop = z3.And(
            s['pc'] == self.STOP,
            p['pc'] == self.STOP,
            self.iguais(s, p, ('pc',)),
        )
        error_error = z3.And(
            s['pc'] == self.ERROR,
            p['pc'] == self.ERROR,
            self.iguais(s, p, ('pc',)),
        )
        return z3.Or(init_skip, skip_stop, skip_left, skip_right,
                     left_skip, left_error, right_skip, right_error,
                     stop_stop, error_error)

    return (trans,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1.6 Estado de erro

    O predicado de erro é simplesmente $pc = ERROR$. Não entra na construção do modelo; é usado nas propriedades, porque é ele que a alínea 3 prova que nunca se verifica num estado alcançável.
    """)
    return


@app.function
def error(self, s):
    return s['pc'] == self.ERROR


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### A classe completa

    Esta célula junta todos os métodos na classe `Multiplicacao`. O `type(nome, (), métodos)` cria uma classe tal como a instrução `class`, mas recebe os métodos num dicionário, o que nos permite tê-los definidos em células separadas. O resultado é exatamente o mesmo: `Multiplicacao(4).declare(0)`, `m.trans(s, p)`, etc. funcionam como numa classe normal.

    As propriedades (`invariante`, `seguro`, `ext`, `seguro_forte`, `final` e `variante`) estão definidas mais à frente, nas secções onde são explicadas. O Marimo trata da ordem de execução, por isso não há problema em a classe usar células que aparecem depois dela.
    """)
    return


@app.cell
def _(
    declare,
    ext,
    final,
    iguais,
    init,
    invariante,
    overflow_shift,
    overflow_soma,
    seguro,
    seguro_forte,
    trans,
    variante,
):
    Multiplicacao = type(
        "Multiplicacao",
        (),
        {
            "__init__": construtor,
            "declare": declare,
            "init": init,
            "overflow_shift": overflow_shift,
            "overflow_soma": overflow_soma,
            "iguais": iguais,
            "trans": trans,
            "error": error,
            "invariante": invariante,
            "seguro": seguro,
            "ext": ext,
            "seguro_forte": seguro_forte,
            "final": final,
            "variante": variante,
        },
    )
    return (Multiplicacao,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 1.7 Validação do modelo

    Antes de passar às provas, quisemos ter a certeza de que o modelo se comporta como o programa original. Para isso gerámos alguns traços com inputs concretos.

    A função `gera_traco` é a da ficha, traduzida para z3py:

    | pySMT | z3py |
    |---|---|
    | `Solver(name="z3")` | `z3.Solver()` |
    | `s.add_assertion(...)` | `solver.add(...)` |
    | `s.solve()` | `solver.check() == z3.sat` |
    | `s.get_model()` | `solver.model()` |
    | `model.get_value(v)` | `model.eval(v, model_completion=True)` |

    Fizemos-lhe três alterações. Em vez de escrever à mão o nome de cada variável na impressão, percorremos as chaves do estado, para a função continuar a funcionar se o estado mudar. Acrescentámos o argumento opcional `extra`, uma função que recebe a lista de estados e devolve restrições adicionais; é com ele que fixamos os inputs nos testes (por exemplo, $a = 3$ e $b = 5$ no estado 0) sem mexer no `init`, que tem de deixar `a` e `b` livres para as provas. E acrescentámos o argumento opcional `nomes`, para o `pc` aparecer com o nome do nodo; o `.as_long()` converte o valor do Z3 num inteiro de Python, que pode então ser usado como chave do dicionário.

    O `model_completion=True` obriga o Z3 a dar um valor também às variáveis que ficaram sem restrições (como `x`, `y` e `z` no estado 0), para os traços mostrarem sempre números. Os valores $x = 0$, $y = 0$, $z = 0$ que aparecem no estado 0 vêm daí e não do `init`, que deixa essas variáveis livres.

    A impressão do traço ficou numa função própria, `imprime_traco`, que é usada também pela `kinduction_always` para mostrar os contra-exemplos.
    """)
    return


@app.function
def imprime_traco(model, states, nomes=None):
    # imprime cada estado do traço, com o pc pelo nome se houver dicionário
    for i, st in enumerate(states):
        partes = []
        for v in st:
            val = model.eval(st[v], model_completion=True)
            if v == 'pc' and nomes is not None:
                val = nomes[val.as_long()]
            partes.append(f"{v} = {val}")
        print(f"  Estado {i}: " + ", ".join(partes))


@app.cell
def _(z3):
    def gera_traco(declare, init, trans, k, extra=None, nomes=None):
        solver = z3.Solver()
        states = [declare(i) for i in range(k)]

        solver.add(init(states[0]))
        for i in range(k - 1):
            solver.add(trans(states[i], states[i + 1]))
        if extra is not None:
            solver.add(extra(states))

        if solver.check() == z3.sat:
            imprime_traco(solver.model(), states, nomes)
        else:
            print("Não há solução")

    return (gera_traco,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Testámos com $n = 4$ dois casos:

    - **$3 \times 5$:** o traço passa por `init → skip → right → skip → left → skip → left → skip → right → skip → stop` e chega a `stop` no estado 10, com $z = 15$. O último estado volta a ser `stop`, por causa do lacete.
    - **$15 \times 15$:** na primeira volta o programa vai a `right` ($z = 15$, $y = 14$); na segunda vai a `left` com $x = 15 = 1111$, e o shift dá *overflow*. O traço chega a `error` no estado 5.
    """)
    return


@app.cell
def _(Multiplicacao, gera_traco, z3):
    m4t = Multiplicacao(4)
    print("=== Alínea 1: simulação do modelo (n = 4) ===\n")

    print("3 x 5 (deve terminar em stop com z = 15):")
    gera_traco(m4t.declare, m4t.init, m4t.trans, 12,
               lambda st: z3.And(st[0]['a'] == 3, st[0]['b'] == 5),
               nomes=m4t.NOMES)

    print("\n15 x 15 (deve ir para error por overflow no shift):")
    gera_traco(m4t.declare, m4t.init, m4t.trans, 8,
               lambda st: z3.And(st[0]['a'] == 15, st[0]['b'] == 15), nomes = m4t.NOMES)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # 2. Invariante $x \cdot y + z = a \cdot b$ por $k$-indução

    ## 2.1 A $k$-indução

    O BMC da ficha procura contra-exemplos até $K$ passos, mas não diz nada sobre execuções mais longas. A $k$-indução permite provar que uma propriedade vale em todos os estados alcançáveis, e funciona como a indução matemática, em dois passos:

    - **Caso base:** partindo do estado inicial, a propriedade é verdadeira nos primeiros $k$ estados.
    - **Passo indutivo:** sempre que a propriedade é verdadeira em $k$ estados seguidos, ligados por transições válidas, também é verdadeira no estado seguinte.

    Na prática, o solver não prova coisas: procura contra-exemplos. Por isso, em cada passo juntamos a negação da propriedade (`z3.Not`) e perguntamos se há alguma situação que cumpra tudo. A leitura dos resultados é a seguinte:

    - Se o **caso base** der `sat`, o solver encontrou uma execução real, a partir do `init`, em que a propriedade falha. A propriedade é **falsa**.
    - Se o **passo indutivo** der `sat`, não podemos concluir nada. O passo indutivo não parte do `init`, por isso os estados encontrados podem ser impossíveis de alcançar. Ou a propriedade é mesmo falsa, ou simplesmente não é $k$-indutiva, e então temos de aumentar $k$ ou reforçá-la.
    - Se **ambos** derem `unsat`, a propriedade está **provada** para todas as execuções.

    Aumentar $k$ obriga o solver a respeitar mais história do programa no passo indutivo, e isso elimina alguns estados impossíveis. Nem sempre chega, como vamos ver na alínea 3.

    A função `kinduction_always` segue a da ficha de verificação indutiva e é genérica: recebe `declare`, `init`, `trans`, a propriedade e $k$, e não depende do modelo da multiplicação, por isso serve para qualquer SFOTS. A única diferença para a da ficha é a impressão: quando um dos casos falha, mostra o contra-exemplo estado a estado (com o argumento opcional `nomes` para o `pc` aparecer pelo nome), para podermos ver se se trata de um estado alcançável ou não.

    A função só considera a propriedade provada quando os dois casos dão `unsat`. Se o solver responder `unknown` (o que pode acontecer com quantificadores, como na alínea 4), a função diz que não conseguiu decidir.
    """)
    return


@app.cell
def _(z3):
    def kinduction_always(declare, init, trans, inv, k, nomes=None):
        # caso base: a partir de init, a propriedade vale nos primeiros k estados?
        base = z3.Solver()
        trace = [declare(i) for i in range(k)]
        base.add(init(trace[0]))
        for i in range(k - 1):
            base.add(trans(trace[i], trace[i + 1]))
        base.add(z3.Not(z3.And([inv(trace[i]) for i in range(k)])))
        r = base.check()
        if r == z3.sat:
            print(f"Caso base falha: a propriedade é violada nos primeiros {k} estados")
            imprime_traco(base.model(), trace, nomes)
            return False
        if r == z3.unknown:
            print("Caso base: o solver não conseguiu decidir")
            return False

        # passo indutivo: k estados seguidos com a propriedade implicam-na no seguinte?
        passo = z3.Solver()
        trace = [declare(i) for i in range(k + 1)]
        for i in range(k):
            passo.add(inv(trace[i]))
            passo.add(trans(trace[i], trace[i + 1]))
        passo.add(z3.Not(inv(trace[k])))
        r = passo.check()
        if r == z3.sat:
            print(f"Passo indutivo falha: a propriedade não é {k}-indutiva")
            imprime_traco(passo.model(), trace, nomes)
            return False
        if r == z3.unknown:
            print("Passo indutivo: o solver não conseguiu decidir")
            return False

        print(f"Propriedade provada por {k}-indução")
        return True

    return (kinduction_always,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 2.2 A propriedade

    O estado inicial está no nodo `init`, onde `x`, `y` e `z` ainda não foram atribuídos, por isso a igualdade $x \cdot y + z = a \cdot b$ podia falhar logo no estado 0. Só a exigimos, então, fora desse nodo:

    $$pc \neq INIT \;\rightarrow\; x \cdot y + z = a \cdot b$$

    Em código usámos `z3.Implies`. Logo a seguir à transição `init → skip`, a igualdade é óbvia: $a \cdot b + 0 = a \cdot b$.

    Convém notar que `*` e `+` em BitVec são feitos módulo $2^n$. Aquilo que estamos realmente a provar é

    $$x \cdot y + z \equiv a \cdot b \pmod{2^n}$$

    e a propriedade vale mesmo quando o produto verdadeiro não cabe em $n$ bits.
    """)
    return


@app.cell
def _(z3):
    def invariante(self, s):
        return z3.Implies(
            s['pc'] != self.INIT,
            s['x'] * s['y'] + s['z'] == s['a'] * s['b'],
        )

    return (invariante,)


@app.cell
def _(Multiplicacao, kinduction_always):
    mk = Multiplicacao(4)
    print("=== Alínea 2: invariante x*y + z == a*b (n = 4) ===\n")
    print("k = 1:")
    kinduction_always(mk.declare, mk.init, mk.trans, mk.invariante, 1, nomes=mk.NOMES)
    print("\nk = 2:")
    kinduction_always(mk.declare, mk.init, mk.trans, mk.invariante, 2, nomes=mk.NOMES)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 2.3 Resultados

    Com $k = 1$, o passo indutivo falha. O contra-exemplo é um estado em `left` com $y$ ímpar: aí a propriedade vale, mas quando se divide $y$ por 2 perde-se o bit arredondado e, no estado seguinte, a igualdade já não se verifica. Só que este estado é **inalcançável**, porque a única forma de entrar em `left` é pela seta `skip → left`, que exige $y$ par. É um falso alarme, causado por o passo indutivo considerar estados arbitrários.

    Nos estados que interessam a propriedade mantém-se. Com $y$ par a divisão é exata e $x \cdot y = (2x) \cdot (y/2)$; no nodo `right`, $x \cdot (y-1) + (z + x) = x \cdot y + z$.

    Com $k = 2$, a propriedade é provada. Agora o estado antes de `left` tem de ser um `skip` que cumpre a guarda, o que obriga $y$ a ser par. O contra-exemplo deixa de existir e os dois passos dão `unsat`.

    Concluímos que $x \cdot y + z = a \cdot b$ (módulo $2^n$) é um invariante do programa fora do nodo `init`.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # 3. Segurança com $a, b < 2^{n/2}$

    Queremos provar que, com o estado inicial reforçado por $a < 2^{n/2} \land b < 2^{n/2}$, o programa nunca chega ao estado de erro. A ideia por trás é simples: com estas condições, $a \cdot b < 2^n$, ou seja, o produto final cabe em $n$ bits, e os valores intermédios nunca passam desse produto.

    ## 3.1 Primeira tentativa

    A propriedade pedida é

    $$\text{seguro}(s) \equiv pc \neq ERROR$$
    """)
    return


@app.cell
def _(z3):
    def seguro(self, s):
        return z3.Not(self.error(s))

    return (seguro,)


@app.cell
def _(Multiplicacao, kinduction_always):
    ms = Multiplicacao(4, restrito=True)
    print("=== Alínea 3: segurança, tentativa direta com 'nunca no error' (n = 4, a, b < 4) ===\n")
    print("k = 1:")
    kinduction_always(ms.declare, ms.init, ms.trans, ms.seguro, 1, nomes=ms.NOMES)
    print("\nk = 2:")
    kinduction_always(ms.declare, ms.init, ms.trans, ms.seguro, 2, nomes=ms.NOMES)
    print("\nk = 3:")
    kinduction_always(ms.declare, ms.init, ms.trans, ms.seguro, 3, nomes=ms.NOMES)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Com $k = 1$, $2$ e $3$, o passo indutivo falha sempre. Os contra-exemplos são estados inventados pelo solver, como $a = b = 0$ com $x$ ou $z$ grandes, a um passo do erro. São estados inalcançáveis (com $a = b = 0$, o $z$ nunca sai de 0), mas cumprem a propriedade, porque "não estar no erro" não diz nada sobre os valores das variáveis. Alguns têm até $a$ ou $b$ acima do limite, já que a restrição está no `init` e o passo indutivo não parte do `init`.

    O caso base, esse, passa sempre: não existe nenhuma execução real que chegue ao erro. O problema está no método e não no programa: a propriedade é verdadeira, só não é $k$-indutiva. E aumentar $k$ não resolve, porque o solver consegue sempre inventar uma história comprida com valores impossíveis.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 3.2 Reforço da propriedade

    Quando uma propriedade é verdadeira mas não é $k$-indutiva, o habitual é reforçá-la com **invariantes auxiliares**: factos que são verdade em todos os estados alcançáveis e que eliminam os estados inventados. Se a propriedade reforçada for provada, a original também fica, porque faz parte dela.

    Precisávamos de algo que limitasse `x` e `z`. A escolha natural foi juntar o invariante da alínea 2 e a restrição dos inputs, mas com a igualdade calculada em **aritmética exata**.

    A igualdade tem de ser exata porque a da alínea 2 é módulo $2^n$, e isso deixa esconder números grandes. Com $n = 4$, por exemplo, o estado `left` com $x = 8$, $y = 2$, $z = 0$ e $a = b = 0$ cumpre $x \cdot y + z = 16 \equiv 0 = a \cdot b \pmod{16}$, mas o shift seguinte dá *overflow*. Só com a igualdade exata é que estes estados ficam de fora.

    Para a calcular, o método `ext` estende cada valor para $2n$ bits com zeros à esquerda (`z3.ZeroExt`). O valor não muda (`1011` passa a `00001011`), mas as contas deixam de dar a volta, porque o produto de dois números de $n$ bits tem no máximo $2n$ bits. O programa continua a ser de $n$ bits; o `ext` só aparece dentro da propriedade, para comparar valores.
    """)
    return


@app.cell
def _(z3):
    def ext(self, v):
        # estende v para 2n bits, com zeros à esquerda
        return z3.ZeroExt(self.n, v)

    return (ext,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    A propriedade reforçada é então:

    $$\text{seguro\_forte}(s) \equiv pc \neq ERROR \;\land\; a < 2^{n/2} \;\land\; b < 2^{n/2} \;\land\; \big(pc \neq INIT \rightarrow x \cdot y + z = a \cdot b\big)$$

    A restrição de $a$ e $b$ tem de estar também na propriedade porque o passo indutivo não usa o `init`. Mas só ela não chega: continua a haver contra-exemplos com $a = b = 0$ (dentro do limite) e $x$ grande.

    Falta ver porque é que isto garante que não há *overflow*. Com $a, b < 2^{n/2}$ temos $a \cdot b < 2^n$, e a igualdade exata dá:

    - no nodo `right` ($y \geq 1$): $z + x \leq z + x \cdot y = a \cdot b < 2^n$, por isso a soma não transborda;
    - no nodo `left` ($y$ par e não nulo, logo $y \geq 2$): $2x \leq x \cdot y \leq a \cdot b < 2^n$, por isso o shift não transborda.
    """)
    return


@app.cell
def _(z3):
    def seguro_forte(self, s):
        x, y, z = self.ext(s['x']), self.ext(s['y']), self.ext(s['z'])
        a, b = self.ext(s['a']), self.ext(s['b'])

        limite = 2 ** (self.n // 2)
        restricao = z3.And(z3.ULT(s['a'], limite), z3.ULT(s['b'], limite))
        igualdade = z3.Implies(s['pc'] != self.INIT, x * y + z == a * b)

        return z3.And(z3.Not(self.error(s)), restricao, igualdade)

    return (seguro_forte,)


@app.cell
def _(Multiplicacao, kinduction_always):
    mf = Multiplicacao(4, restrito=True)
    print("=== Alínea 3: segurança com a propriedade reforçada (n = 4, a, b < 4) ===\n")
    print("k = 1:")
    kinduction_always(mf.declare, mf.init, mf.trans, mf.seguro_forte, 1, nomes=mf.NOMES)
    print("\nk = 2:")
    kinduction_always(mf.declare, mf.init, mf.trans, mf.seguro_forte, 2, nomes=mf.NOMES)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 3.3 Resultados

    Com $k = 1$, o passo indutivo volta a falhar, por causa de um estado inalcançável do mesmo género dos da alínea 2 (por exemplo, `right` com $y = 0$, em que $y - 1$ dá a volta).

    Com $k = 2$, a propriedade reforçada é provada. Como ela inclui $pc \neq ERROR$, fica provado que, a partir do estado inicial restrito, **o estado de erro nunca é alcançado**.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 3.4 A restrição no estado inicial é mesmo necessária

    Se tirarmos a restrição do `init`, a mesma prova falha logo no **caso base**: o solver pode começar com $a$ ou $b$ acima do limite, e a propriedade reforçada falha no estado 0. Isto bate certo com o traço $15 \times 15$ da secção 1.7, que chega mesmo ao erro. É, portanto, a condição $a, b < 2^{n/2}$ do enunciado que garante a segurança.
    """)
    return


@app.cell
def _(Multiplicacao, kinduction_always):
    mn = Multiplicacao(4)   # sem a restrição
    print("=== Alínea 3: propriedade reforçada SEM a restrição no init (n = 4) ===\n")
    print("(deve falhar no caso base: o erro é alcançável)")
    kinduction_always(mn.declare, mn.init, mn.trans, mn.seguro_forte, 2, nomes=mn.NOMES)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # 4. Terminação

    ## 4.1 A propriedade

    Queremos provar que o programa termina para quaisquer $a$ e $b$, isto é, no modelo sem a restrição da alínea 3. Sem essa restrição pode haver *overflow*, e o programa pode acabar em erro. Por isso, "terminar" quer dizer chegar a um estado final, `stop` ou `error`:

    $$F\,(pc = STOP \lor pc = ERROR)$$

    Esta é uma propriedade de animação ("algo de bom acaba por acontecer") e não um invariante, por isso a $k$-indução não a prova diretamente. O `bmc_eventually` da ficha também não serve, porque só procura contra-exemplos até um certo limite e não prova nada. Como os estados `stop` e `error` têm um lacete, chegar a um deles é o mesmo que ficar lá para sempre, por isso a propriedade pode escrever-se no padrão da ficha de verificação indutiva:

    $$F\,(G\,(pc = STOP \lor pc = ERROR))$$

    O método `final` diz se um estado é final.
    """)
    return


@app.cell
def _(z3):
    def final(self, s):
        return z3.Or(s['pc'] == self.STOP, s['pc'] == self.ERROR)

    return (final,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 4.2 O método do variante

    Seguimos a técnica da ficha de verificação indutiva: reduzir a propriedade de animação a invariantes, que já sabemos provar com a `kinduction_always`. Para isso precisamos de um **variante**, uma função $V$ dos estados que cumpra três condições:

    1. **Nunca é negativo:** $G\,(V(s) \geq 0)$.
    2. **Desce sempre, ou chega a 0:** $G\,\big(\forall s'.\ \mathit{trans}(s, s') \rightarrow V(s') < V(s) \lor V(s') = 0\big)$.
    3. **Quando é 0, o programa terminou:** $G\,\big(V(s) = 0 \rightarrow \mathit{final}(s)\big)$.

    Se as três se verificarem, o programa termina: um inteiro não negativo não pode descer para sempre, por isso acaba por chegar a 0, e quando é 0 o programa está num estado final.

    O candidato óbvio seria $y$, mas não funciona sozinho: fica igual nas setas que saem de `skip`, e pode subir em `init → skip` (onde passa a valer $b$). Por isso juntámos a $y$ um peso que depende do nodo, e demos o valor 0 aos estados finais:

    | Nodo | Valor de $V$ |
    |---|---|
    | `init` | $3 \cdot 2^n + 3$ |
    | `skip` | $3y + 2$ |
    | `left`, `right` | $3y + 1$ |
    | `stop`, `error` | $0$ |
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    Seta a seta, $V$ desce (ou passa a 0) assim:

    | Seta | Porque é que a condição 2 se verifica |
    |---|---|
    | `init → skip` | $V(init)$ é maior do que qualquer outro valor ($3y + 2 \leq 3(2^n - 1) + 2$) |
    | `skip → left`, `skip → right` | $y$ igual, o peso passa de 2 para 1 |
    | `left → skip` | $y' = y/2 \leq y - 1$ (porque $y \geq 2$), $3y$ desce pelo menos 3 e o peso sobe 1 |
    | `right → skip` | $y' = y - 1$, $3y$ desce 3 e o peso sobe 1 |
    | `skip → stop`, `left → error`, `right → error` | o estado seguinte é final, logo $V(s') = 0$ |
    | `stop → stop`, `error → error` | $V(s') = 0$ |

    O fator 3 está lá para a descida de $3y$ compensar a subida do peso. O valor 0 nos estados finais é o que faz os lacetes cumprirem a condição 2 (pela alternativa $V(s') = 0$) e o que torna a condição 3 verdadeira: nos estados não finais, $V \geq 1$.

    No código, convertemos $y$ para inteiro com `z3.BV2Int` (sem sinal), para $3y$ não dar a volta. Com isto, $V \geq 0$ é imediato: o `BV2Int` dá sempre um valor entre $0$ e $2^n - 1$.

    Como exemplo, no traço $3 \times 5$ com $n = 4$ o variante passa por $51, 17, 16, 14, 13, 8, 7, 5, 4, 2, 0$, sempre a descer até `stop`.
    """)
    return


@app.cell
def _(z3):
    def variante(self, s):
        peso = z3.If(s['pc'] == self.SKIP, 2, 1)   # skip = 2, left e right = 1
        return z3.If(self.final(s), 0,             # stop e error valem 0
               z3.If(s['pc'] == self.INIT,
                     3 * 2 ** self.n + 3,          # init: maior do que qualquer outro
                     3 * z3.BV2Int(s['y']) + peso))

    return (variante,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 4.3 As três condições como invariantes

    Cada condição é uma propriedade de um estado, por isso é provada com a `kinduction_always`, tal como as das alíneas anteriores. As três funções seguintes constroem essas propriedades a partir de qualquer variante, por isso também são genéricas:

    - `nao_negativo(V)` dá a condição 1;
    - `decrescente(declare, trans, V)` dá a condição 2. O "para todo o estado seguinte" é escrito com `z3.ForAll`, sobre uma cópia nova das variáveis criada com `declare('_prox')` (nomes como `x_prox`, que não chocam com os `x0`, `x1`, … da $k$-indução);
    - `zero_final(V, fim)` dá a condição 3.

    Não foi preciso nenhum invariante auxiliar. No passo indutivo, o estado em que a condição é verificada tem sempre um estado anterior ligado por `trans`, e isso basta para excluir os estados impossíveis: por exemplo, um estado em `right` tem de vir de `skip` pela seta que exige $y$ ímpar, por isso $y \geq 1$ e $y - 1$ não dá a volta.
    """)
    return


@app.cell
def _(z3):
    def nao_negativo(V):
        # condição 1: V(s) >= 0
        return lambda s: V(s) >= 0

    def decrescente(declare, trans, V):
        # condição 2: para todo o s' com trans(s, s'), V(s') < V(s) ou V(s') = 0
        def prop(s):
            p = declare('_prox')
            return z3.ForAll(list(p.values()),
                             z3.Implies(trans(s, p), z3.Or(V(p) < V(s), V(p) == 0)))
        return prop

    def zero_final(V, fim):
        # condição 3: V(s) = 0 implica que o programa terminou
        return lambda s: z3.Implies(V(s) == 0, fim(s))

    return decrescente, nao_negativo, zero_final


@app.cell
def _(Multiplicacao, decrescente, kinduction_always, nao_negativo, zero_final):
    mt4 = Multiplicacao(4)
    V4 = mt4.variante

    print("=== Alínea 4: terminação para quaisquer a e b (n = 4) ===\n")
    print("1. O variante nunca é negativo:")
    kinduction_always(mt4.declare, mt4.init, mt4.trans, nao_negativo(V4), 1, nomes=mt4.NOMES)
    print("\n2. O variante desce sempre ou chega a 0:")
    kinduction_always(mt4.declare, mt4.init, mt4.trans, decrescente(mt4.declare, mt4.trans, V4), 1, nomes=mt4.NOMES)
    print("\n3. Quando o variante é 0, o programa terminou:")
    kinduction_always(mt4.declare, mt4.init, mt4.trans, zero_final(V4, mt4.final), 1, nomes=mt4.NOMES)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 4.4 Resultados

    As três condições são provadas por 1-indução, com $n = 4$, $6$ e $8$. Concluímos que o programa termina sempre, em `stop` ou em `error`, sejam quais forem $a$ e $b$.
    """)
    return


@app.cell
def _(Multiplicacao, decrescente, kinduction_always, nao_negativo, zero_final):
    print("=== Alíneas 3 e 4 com outros tamanhos de n ===")
    for _nb in (6, 8):
        print(f"\n--- n = {_nb} ---")
        print("Alínea 3 (seguro_forte, k = 2):")
        _mf = Multiplicacao(_nb, restrito=True)
        kinduction_always(_mf.declare, _mf.init, _mf.trans, _mf.seguro_forte, 2, nomes=_mf.NOMES)
        print("Alínea 4 (as três condições do variante, k = 1):")
        _mv = Multiplicacao(_nb)
        _V = _mv.variante
        kinduction_always(_mv.declare, _mv.init, _mv.trans, nao_negativo(_V), 1, nomes=_mv.NOMES)
        kinduction_always(_mv.declare, _mv.init, _mv.trans, decrescente(_mv.declare, _mv.trans, _V), 1, nomes=_mv.NOMES)
        kinduction_always(_mv.declare, _mv.init, _mv.trans, zero_final(_V, _mv.final), 1, nomes=_mv.NOMES)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Conclusão

    - **Alínea 1:** modelámos o autómato como um SFOTS em Z3, com BitVecs sem sinal, um único estado de erro, condições de *overflow* explícitas e a prioridade do erro. Validámos o modelo com traços concretos.
    - **Alínea 2:** $x \cdot y + z = a \cdot b$ (módulo $2^n$) é um invariante fora do nodo `init`. Não é 1-indutivo, por causa de estados inalcançáveis, mas é provado por 2-indução.
    - **Alínea 3:** com $a, b < 2^{n/2}$, o erro nunca é alcançado. A propriedade "nunca no erro" não é $k$-indutiva, por isso reforçámo-la com a restrição dos inputs e com o invariante da alínea 2 em aritmética exata. A propriedade reforçada é provada por 2-indução; sem a restrição do enunciado, a prova falha.
    - **Alínea 4:** o programa termina sempre, em `stop` ou em `error`. Seguindo a técnica da ficha, reduzimos a terminação a três invariantes sobre o variante $V = 3y + \text{peso}(pc)$ (com $V = 0$ nos estados finais), todos provados por 1-indução com a mesma `kinduction_always`.
    """)
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Conversa com a IA

    O trabalho foi desenvolvido com a ajuda de um assistente de IA. A conversa completa pode ser consultada aqui: [conversa com o assistente](https://claude.ai/share/02bb724e-4b6d-40a0-934d-865a9608c41a)
    """)
    return


if __name__ == "__main__":
    app.run()
