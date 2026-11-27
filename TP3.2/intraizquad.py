import marimo

__generated_with = "0.25.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import z3
    import time

    return mo, time, z3


@app.cell
def _(mo):
    mo.mermaid("""
    graph TD
        system(["system: havoc n"]) -- "0 ≤ n < B ∧ r = 0 ∧ s = 1 ∧ t = 1" --> loop
        loop{"loop"} -- "s ≤ n" --> body
        loop -- "s > n" --> stop(["stop"])
        body["body: r, t = r+1, t+2 ; s = s+t"] -- "¬overflow" --> loop
        body -- "overflow" --> error(["error"])
    """)
    return


@app.cell
def _():
    # --- construtor ---------------------------------------------------
    def construtor(self, W, B, tipo='int'):
        self.W = W                  # número de bits
        self.B = B                  # limite do input: 0 <= n < B
        self.tipo = tipo            # 'int' (inteiros sem limite) ou 'bv' (BitVec de W bits)
        self.L = 2**W - 1           # maior valor sem sinal em W bits
        self.locais = ['system', 'loop', 'body', 'stop', 'error']

    return (construtor,)


@app.cell
def _(z3):
    # --- variáveis: uma cópia do estado ------------------------------
    def declare(self, sufixo):
        # sufixo '' = estado antes, '_' = estado depois
        nomes = ['n', 'r', 's', 't']
        if self.tipo == 'bv':
            return {v: z3.BitVec(v + sufixo, self.W) for v in nomes}
        return {v: z3.Int(v + sufixo) for v in nomes}

    return (declare,)


@app.cell
def _(z3):
    # --- comparações: sem sinal em BitVec, normais em Int ------------
    def le(self, a, b):                     # a <= b
        return z3.ULE(a, b) if self.tipo == 'bv' else a <= b

    def lt(self, a, b):                     # a < b
        return z3.ULT(a, b) if self.tipo == 'bv' else a < b

    # --- condição do input: 0 <= n < B --------------------------------
    def entrada(self, n):
        if self.tipo == 'bv':
            # sem sinal, 0 <= n é sempre verdade
            # se B > L, então n < B é sempre verdade (e B nem cabe em W bits)
            if self.B > self.L:
                return z3.BoolVal(True)
            return z3.ULT(n, z3.BitVecVal(self.B, self.W))
        return z3.And(0 <= n, n < self.B)

    return entrada, le, lt


@app.cell
def _(z3):
    # --- predicado de erro, avaliado no estado DEPOIS do body ---------
    def overflow(self, st):
        if self.tipo == 'bv':
            # depois do body, s já é (s + t) mod 2^W com o t novo;
            # a soma deu a volta sse o resultado ficou menor que a parcela t
            return z3.ULT(st['s'], st['t'])
        return st['s'] > self.L

    return (overflow,)


@app.cell
def _(z3):
    # --- variáveis que não mudam ---------------------------------------
    def iguais(self, s, p, mudam=()):
        return z3.And([p[v] == s[v] for v in s if v not in mudam])

    # --- transição de cada local: T_l(s, p) ----------------------------
    def T(self, local, s, p):
        if local == 'system':
            # havoc(n): o n fica livre, o resto igual
            return self.iguais(s, p, ('n',))
        if local == 'body':
            # r, t = r+1, t+2 ; s = s + t  (com o t novo)
            return z3.And(p['r'] == s['r'] + 1,
                          p['t'] == s['t'] + 2,
                          p['s'] == s['s'] + s['t'] + 2,
                          self.iguais(s, p, ('r', 't', 's')))
        return self.iguais(s, p)            # loop, stop e error não mudam nada

    return T, iguais


@app.cell
def _(z3):
    # --- ramos do CFA: (origem, destino, guarda) ------------------------
    # a guarda é uma função que recebe um estado e devolve a fórmula;
    # as guardas que saem do body recebem o estado DEPOIS do body
    def ramos(self):
        return [
            ('system', 'loop',  lambda st: z3.And(self.entrada(st['n']),
                                                  st['r'] == 0, st['s'] == 1, st['t'] == 1)),
            ('loop',   'body',  lambda st: self.le(st['s'], st['n'])),
            ('loop',   'stop',  lambda st: self.lt(st['n'], st['s'])),
            ('body',   'loop',  lambda st: z3.Not(self.overflow(st))),
            ('body',   'error', lambda st: self.overflow(st)),
        ]

    return (ramos,)


@app.cell
def _(z3):
    # --- weakest pre-condition de cada local ----------------------------
    def wp(self, local, Q, st):
        if local == 'body':
            # atribuição como substituição simultânea (ficha 11)
            return z3.substitute(Q, (st['r'], st['r'] + 1),
                                    (st['t'], st['t'] + 2),
                                    (st['s'], st['s'] + st['t'] + 2))
        # loop, stop e error: identidade. system: o havoc de n é tratado
        # deixando n livre e perguntando se a fórmula é tautologia (para todo o n)
        return Q

    # --- equações wp, desdobradas N vezes ---------------------------------
    def equacoes(self, N, stop, error):
        st = self.declare('')
        pred = {'stop': stop, 'error': error, 'loop': z3.BoolVal(True), 'body': z3.BoolVal(True)}

        def lado_direito(origem):
            # conjunção de (guarda -> destino) para os ramos que saem de `origem`
            return z3.And([z3.Implies(g(st), pred[d]) for o, d, g in self.ramos() if o == origem])

        for _ in range(N):
            pred['body'] = z3.simplify(self.wp('body', lado_direito('body'), st))
            pred['loop'] = z3.simplify(self.wp('loop', lado_direito('loop'), st))
        return self.wp('system', lado_direito('system'), st)

    # --- "é tautologia" ---------------------------------------------------
    def tautologia(self, f):
        s = z3.Solver()
        s.add(z3.Not(f))
        return s.check() == z3.unsat

    # --- procura o primeiro N em que a segurança falha, e um n que falha -----
    def seguro_ate(self, K):
        n = self.declare('')['n']
        for N in range(1, K + 1):
            s = z3.Solver()
            s.add(z3.Not(self.equacoes(N, z3.BoolVal(True), z3.BoolVal(False))))
            if s.check() == z3.sat:
                return N, s.model()[n]
        return None

    return equacoes, seguro_ate, tautologia, wp


@app.cell
def _(
    T,
    construtor,
    declare,
    entrada,
    equacoes,
    iguais,
    le,
    lt,
    overflow,
    ramos,
    seguro_ate,
    tautologia,
    wp,
):
    # --- a classe: junta os métodos -------------------------------------
    RaizQuadrada = type("RaizQuadrada", (), {
        "__init__": construtor,
        "declare": declare,
        "le": le, "lt": lt, "entrada": entrada,
        "overflow": overflow,
        "iguais": iguais, "T": T,
        "ramos": ramos,
        "wp": wp, "equacoes": equacoes, "tautologia": tautologia, "seguro_ate": seguro_ate,
    })
    return (RaizQuadrada,)


@app.cell
def _(RaizQuadrada):
    # teste: os ramos, com as guardas aplicadas ao estado
    _cfa = RaizQuadrada(4, 10)
    _st = _cfa.declare('')
    for _o, _d, _g in _cfa.ramos():
        print(_o, '->', _d, ':', _g(_st))
    return


@app.cell
def _(RaizQuadrada, z3):
    # alínea 1: a wp em código (segurança: stop = True, error = False)
    for _tipo in ['int', 'bv']:
        for _B in [9, 10]:
            _cfa = RaizQuadrada(4, _B, _tipo)
            _ok = _cfa.tautologia(_cfa.equacoes(6, z3.BoolVal(True), z3.BoolVal(False)))
            _falha = _cfa.seguro_ate(6)
            print(f"{_tipo:3} W=4 B={_B}: tautologia = {_ok}, "
                  + ("seguro até 6 voltas" if _falha is None
                     else f"INSEGURO na volta {_falha[0]} com n = {_falha[1]}"))
    return


@app.cell
def _(z3):
    # alínea 2: sistema de CHCs orientado às pré-condições
    def vc_gen_pre(cfa):
        X, X_ = cfa.declare(''), cfa.declare('_')
        V, V_ = list(X.values()), list(X_.values())

        # um predicado P_l por local
        P = {l: z3.Function('P_' + l, *[v.sort() for v in V], z3.BoolSort()) for l in cfa.locais}

        vc_init = z3.ForAll(V, P['system'](*V))                      # True -> P_system
        vc_ind = [z3.ForAll(V + V_,                                   # T_a ∧ sw(X') ∧ P_a -> P_b'
                            z3.Implies(z3.And(P[a](*V), cfa.T(a, X, X_), g(X_)), P[b](*V_)))
                  for a, b, g in cfa.ramos()]
        vc_bad = z3.ForAll(V, z3.Implies(P['error'](*V), z3.BoolVal(False)))  # P_error -> False
        return [vc_init] + vc_ind + [vc_bad], P

    # alínea 2: sistema de CHCs orientado às pós-condições
    def vc_gen_pos(cfa):
        X, X_ = cfa.declare(''), cfa.declare('_')
        V, V_ = list(X.values()), list(X_.values())

        # um predicado Q_l por local
        Q = {l: z3.Function('Q_' + l, *[v.sort() for v in V], z3.BoolSort()) for l in cfa.locais}

        vc_init = z3.ForAll(V + V_, z3.Implies(cfa.T('system', X, X_), Q['system'](*V_)))  # T_system -> Q_system'
        vc_ind = [z3.ForAll(V + V_,                                   # T_b ∧ sw(X) ∧ Q_a -> Q_b'
                            z3.Implies(z3.And(Q[a](*V), g(X), cfa.T(b, X, X_)), Q[b](*V_)))
                  for a, b, g in cfa.ramos()]
        vc_bad = z3.ForAll(V, z3.Implies(Q['error'](*V), z3.BoolVal(False)))  # Q_error -> False
        return [vc_init] + vc_ind + [vc_bad], Q

    return vc_gen_pos, vc_gen_pre


@app.cell
def _(time, z3):
    # dá as CHCs ao Spacer e devolve (resultado, segundos)
    def mede(vc, timeout_ms=20000):
        s = z3.SolverFor('HORN')
        s.set('timeout', timeout_ms)
        s.add(vc)
        t0 = time.time()
        r = s.check()
        return r, round(time.time() - t0, 2)

    return (mede,)


@app.cell
def _(RaizQuadrada, mede, vc_gen_pos, vc_gen_pre):
    # alínea 2: Int contra BitVec, W pequeno
    for _W, _B in [(4, 9), (4, 10), (6, 49), (6, 50)]:
        for _tipo in ['int', 'bv']:
            _pre = mede(vc_gen_pre(RaizQuadrada(_W, _B, _tipo))[0])
            _pos = mede(vc_gen_pos(RaizQuadrada(_W, _B, _tipo))[0])
            print(f"{_tipo:3} W={_W} B={_B}  pre: {_pre}  pos: {_pos}")
    return


@app.cell
def _(RaizQuadrada, mede, vc_gen_pos, vc_gen_pre):
    # alínea 2: até onde aguenta o Int
    for _W in [8, 10, 12]:
        _B = (2**(_W // 2) - 1)**2
        _pre = mede(vc_gen_pre(RaizQuadrada(_W, _B, 'int'))[0], timeout_ms=60000)
        _pos = mede(vc_gen_pos(RaizQuadrada(_W, _B, 'int'))[0], timeout_ms=60000)
        print(f"int W={_W} B={_B}  pre: {_pre}  pos: {_pos}")
    return


@app.cell
def _(RaizQuadrada, vc_gen_pre, z3):
    # o que o Spacer encontrou: a pré-condição de cada local
    _cfa = RaizQuadrada(4, 9)
    _vc, _P = vc_gen_pre(_cfa)
    _s = z3.SolverFor('HORN')
    _s.add(_vc)
    if _s.check() == z3.sat:
        _m = _s.model()
        _V = list(_cfa.declare('').values())
        # a do body lê-se bem; a do loop e a do error são mais compridas
        # (o error vem escrito com um Exists impossível, ou seja, equivale a False)
        print('body :', _m.eval(_P['body'](*_V)))
    return


if __name__ == "__main__":
    app.run()
