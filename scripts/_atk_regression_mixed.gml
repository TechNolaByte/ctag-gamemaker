#macro Config:SPEED 60
#macro GRAVITY 0.5

/// @description spawn an enemy
/// @param {real} x the x pos
/// @param y the y pos
function spawn(x, y) {
    return x + y;
}

enum Dir {
    Up = 1 << 0,
    Down = 1 << 1,
    Both = Up | Down
}

/// @desc old style extension
#define legacy_init
