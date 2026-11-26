import marimo

__generated_with = "0.25.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import z3

    return mo, z3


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
def _(z3):
    class Raiz:
        def __init__(self, W, B):
            self.W = W
            self.B = B
            self.L = 2**W -1

            # variáveis antes (V) e depois (V_) de cada passo
            n, r, s, t = z3.Ints('n r s t')
            n_, r_, s_, t_ = z3.Ints('n_ r_ s_ t_')
            self.V = [n, r, s, t]
            self.V_ = [n_, r_, s_, t_]

        def frame(self, *mudam):
            # as variáveis que não estão em `mudam` ficam iguais
            return z3.And([v_ == v for v, v_ in zip(self.V,self.V_) if v not in mudam])

        def arestas(self):
            n, r, s, t = self.V
            n_, r_, s_, t_ = self.V_
            B, L = self.B, self.L

            return[
                ('system', 'loop', z3.And(0<= n_, n_< B, r_==0, s_==1, t_==1)),
                ('loop', 'body', z3.And(s <= n, self.frame())),
                ('loop', 'stop', z3.And(s > n, self.frame())),
                ('body', 'loop', z3.And(s + t + 2 <= L,
                                           r_ == r+1, t_ == t+2, s_==s+t+2, n_ == n)),
                ('body', 'error', z3.And(s+t+2>L, self.frame()))
            ]
        def transicao(self, local):
            # o que cada local FAZ às variáveis
            n, r, s, t = self.V
            n_, r_, s_, t_ = self.V_
            if local == 'system':
                # INPUT n, assume 0 <= n < B, r, s, t = 0, 1, 1
                return z3.And(0 <= n_, n_ < self.B, r_ == 0, s_ == 1, t_ == 1)
            if local == 'body':
                # r, t = r+1, t+2 ; s = s+t
                return z3.And(r_ == r + 1, t_ == t + 2, s_ == s + t + 2, n_ == n)
            return self.frame()          # loop, stop e error não mexem em nada

        def guardas(self):
            # a CONDIÇÃO de cada seta, sobre os valores à saída do local de onde parte
            n, r, s, t = self.V
            L = self.L
            return [
                ('system', 'loop',  z3.BoolVal(True)),   # passa sempre
                ('loop',   'body',  s <= n),
                ('loop',   'stop',  s > n),
                ('body',   'loop',  s <= L),             # o s já é o novo: cabe
                ('body',   'error', s > L),              # o s já é o novo: rebentou
            ]

    return (Raiz,)


@app.cell
def _(z3):
    class RaizBV:
        def __init__(self, W, B):
            self.W = W
            self.B = B
            self.L = 2**W - 1
            n, r, s, t = z3.BitVecs('n r s t', W)            # 1. BitVec de W bits
            n_, r_, s_, t_ = z3.BitVecs('n_ r_ s_ t_', W)
            self.V = [n, r, s, t]
            self.V_ = [n_, r_, s_, t_]

        def frame(self):
            return z3.And([v_ == v for v, v_ in zip(self.V, self.V_)])

        def cabe(self, s, t):
            # 3. overflow: faz a soma s + t + 2 com 2 bits a mais, para não dar a volta,
            #    e vê se o resultado ainda é <= L
            return z3.ULE(z3.ZeroExt(2, s) + z3.ZeroExt(2, t) + 2,
                          z3.BitVecVal(self.L, self.W + 2))

        def arestas(self):                                    # para o vc_gen_pre
            n, r, s, t = self.V
            n_, r_, s_, t_ = self.V_
            return [
                ('system', 'loop',  z3.And(z3.ULT(n_, self.B), r_ == 0, s_ == 1, t_ == 1)),
                ('loop',   'body',  z3.And(z3.ULE(s, n), self.frame())),     # 2. comparações sem sinal
                ('loop',   'stop',  z3.And(z3.UGT(s, n), self.frame())),
                ('body',   'loop',  z3.And(self.cabe(s, t),
                                           r_ == r + 1, t_ == t + 2, s_ == s + t + 2, n_ == n)),
                ('body',   'error', z3.And(z3.Not(self.cabe(s, t)), self.frame())),
            ]

        def transicao(self, local):                           # para o vc_gen_pos
            n, r, s, t = self.V
            n_, r_, s_, t_ = self.V_
            if local == 'system':
                return z3.And(z3.ULT(n_, self.B), r_ == 0, s_ == 1, t_ == 1)
            if local == 'body':
                return z3.And(r_ == r + 1, t_ == t + 2, s_ == s + t + 2, n_ == n)
            return self.frame()

        def guardas(self):                                    # para o vc_gen_pos
            n, r, s, t = self.V
            return [
                ('system', 'loop',  z3.BoolVal(True)),
                ('loop',   'body',  z3.And(z3.ULE(s, n), self.cabe(s, t))),
                ('loop',   'stop',  z3.UGT(s, n)),
                ('loop',   'error', z3.And(z3.ULE(s, n), z3.Not(self.cabe(s, t)))),
                ('body',   'loop',  z3.BoolVal(True)),
            ]

    return (RaizBV,)


@app.cell
def _(Raiz):
    _cfa = Raiz(4, 10)
    for _a, _b, _T in _cfa.arestas():
        print(_a, '->', _b, ':', _T)
    return


@app.cell
def _(z3):
    def wp_iterativo(cfa, K):
        n, r, s, t = cfa.V
        B, L = cfa.B, cfa.L

        stop = z3.BoolVal(True)      # segurança: stop = True
        error = z3.BoolVal(False)    #            error = False

        def wp_body(Q):
            # r = r+1 ; t = t+2 ; s = s+t  como substituição (em simultâneo)
            return z3.substitute(Q, (r, r + 1), (t, t + 2), (s, s + t + 2))

        loop = z3.BoolVal(True)                  # loop_0 = True
        for k in range(1, K + 1):
            body = wp_body(z3.And(z3.Implies(s > L, error),
                                  z3.Implies(s <= L, loop)))
            loop = z3.simplify(z3.And(z3.Implies(s <= n, body),
                                      z3.Implies(s > n, stop)))
            system = z3.Implies(z3.And(0 <= n, n < B, r == 0, s == 1, t == 1), loop)

            # system é tautologia  <=>  Not(system) é unsat
            solver = z3.Solver()
            solver.add(z3.Not(system))
            if solver.check() == z3.sat:
                print(f"k = {k}: INSEGURO, por exemplo com n = {solver.model()[n]}")
                return False
        print(f"seguro até {K} iterações do ciclo")
        return True

    return (wp_iterativo,)


@app.cell
def _(Raiz, wp_iterativo):
    wp_iterativo(Raiz(4, 9), 6)
    wp_iterativo(Raiz(4, 10), 6)
    return


@app.cell
def _(z3):
    def vc_gen_pre(cfa):
        n, r, s, t = cfa.V                 # variáveis de antes
        n_, r_, s_, t_ = cfa.V_            # variáveis de depois
        V, V_ = cfa.V, cfa.V_

        # 1. criar os predicados (um por local), como o Inv da aula
        P = {}
        for l in ['system', 'loop', 'body', 'stop', 'error']:
            P[l] = z3.Function('P_' + l, *[v.sort() for v in V], z3.BoolSort())

        # 2. início (vc_init da aula): P_system vale sempre
        vc_init = z3.ForAll(V, P['system'](n, r, s, t))

        # 3. transições (vc_ind da aula): uma por seta
        vc_ind = []
        for a, b, T in cfa.arestas():
            vc_ind.append(z3.ForAll(V + V_,
                          z3.Implies(z3.And(P[a](n, r, s, t), T), P[b](n_, r_, s_, t_))))

        # 4. erro (vc_bad da aula): nunca se chega ao error
        vc_bad = z3.ForAll(V, z3.Implies(P['error'](n, r, s, t), z3.BoolVal(False)))

        return [vc_init] + vc_ind + [vc_bad], P

    return (vc_gen_pre,)


@app.cell
def _(Raiz, vc_gen_pre, z3):
    _vc, _P = vc_gen_pre(Raiz(4, 9))
    _res = z3.SolverFor('HORN')
    _res.add(_vc)
    print(_res.check())     # sat = seguro
    return


@app.cell
def _(z3):
    def vc_gen_pos(cfa):
        n, r, s, t = cfa.V
        n_, r_, s_, t_ = cfa.V_
        V, V_ = cfa.V, cfa.V_

        # 1. os predicados, agora Q
        Q = {}
        for l in ['system', 'loop', 'body', 'stop', 'error']:
            Q[l] = z3.Function('Q_' + l, *[v.sort() for v in V], z3.BoolSort())

        # 2. início: depois do que o system faz, vale Q_system
        vc_init = z3.ForAll(V + V_, z3.Implies(cfa.transicao('system'), Q['system'](n_, r_, s_, t_)))

        # 3. uma por seta: Q_a(antes) ∧ guarda ∧ o que b faz  ->  Q_b(depois)
        vc_ind = []
        for a, b, sw in cfa.guardas():
            vc_ind.append(z3.ForAll(V + V_,
                          z3.Implies(z3.And(Q[a](n, r, s, t), sw, cfa.transicao(b)),
                                     Q[b](n_, r_, s_, t_))))

        # 4. erro: nunca se chega ao error
        vc_bad = z3.ForAll(V, z3.Implies(Q['error'](n, r, s, t), z3.BoolVal(False)))

        return [vc_init] + vc_ind + [vc_bad], Q

    return (vc_gen_pos,)


@app.cell
def _(Raiz, vc_gen_pos, z3):
    for _W, _B in [(4, 9), (4, 10), (6, 49), (6, 50)]:
        _vc, _Q = vc_gen_pos(Raiz(_W, _B))
        _s = z3.SolverFor('HORN')
        _s.add(_vc)
        print(f"W = {_W}, B = {_B}: {_s.check()}")
    return


@app.cell
def _(z3):
    import time

    def mede(vc, timeout_ms=20000):
        # dá as CHCs ao Spacer e devolve (resultado, segundos que demorou)
        s = z3.SolverFor('HORN')
        s.set('timeout', timeout_ms)      # desiste ao fim de 20 s e responde unknown
        s.add(vc)
        t0 = time.time()
        r = s.check()
        return r, round(time.time() - t0, 2)

    return (mede,)


@app.cell
def _(Raiz, RaizBV, mede, vc_gen_pos, vc_gen_pre):
    for _W, _B in [(4, 9), (4, 10), (6, 49), (6, 50)]:
        for _nome, _cls in [('Int', Raiz), ('BitVec', RaizBV)]:
            _pre = mede(vc_gen_pre(_cls(_W, _B))[0])
            _pos = mede(vc_gen_pos(_cls(_W, _B))[0])
            print(f"{_nome:6} W={_W} B={_B}  pre: {_pre}  pos: {_pos}")
    return


@app.cell
def _(Raiz, mede, vc_gen_pos, vc_gen_pre):
    for _W in [8, 10, 12]:
        _B = (2**(_W // 2) - 1)**2          # o B máximo (ver alínea 3)
        _pre = mede(vc_gen_pre(Raiz(_W, _B))[0], timeout_ms=60000)
        _pos = mede(vc_gen_pos(Raiz(_W, _B))[0], timeout_ms=60000)
        print(f"Int W={_W} B={_B}  pre: {_pre}  pos: {_pos}")
    return


if __name__ == "__main__":
    app.run()
