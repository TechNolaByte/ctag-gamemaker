enum Flags {
    A = 1 << 0,
    B = 1 << 1,
    C = 1 << A | 1 << B
}
