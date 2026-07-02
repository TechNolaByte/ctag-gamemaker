function Vec(_x, _y) constructor {
    x = _x;
    y = _y;
    /// @description add another vector
    /// @param {Vec} o
    add = function(o) {
        return x + o.x;
    }
}
