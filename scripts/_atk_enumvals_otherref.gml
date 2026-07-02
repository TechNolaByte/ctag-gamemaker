enum Base {
    X = 1,
    Y = 2
}

enum Derived {
    P = Base.X,
    Q = Base.Y,
    R = Base.X | Base.Y
}
