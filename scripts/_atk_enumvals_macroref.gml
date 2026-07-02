#macro BASE_VAL 5
#macro SHIFT 2

enum WithMacro {
    A = BASE_VAL,
    B = BASE_VAL << SHIFT,
    C
}
