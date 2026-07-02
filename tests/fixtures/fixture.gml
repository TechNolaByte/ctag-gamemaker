// header comment: function ignored_a() {}   enum IgnoredEnum { X }
/* block comment:
   function ignored_b() {}
   #macro IGNORED_MACRO 1
*/

#macro MAX_HP 100
#macro Windows:PLATFORM_NAME "win"
#macro LONG_MACRO a + \
    b + \
    c

globalvar g_alpha, g_beta;

enum Color {
    Red,
    Green = 2,
    Blue,
}

function TargetPosition(_x, _y, _margin = 8) constructor {
    x = _x;
    y = _y;
    margin = _margin;

    static reach = function(_o, _m = undefined) {
        var _mm = is_undefined(_m) ? margin : _m;
        return point_distance(_o.x, _o.y, x, y) <= _mm;
    }

    static label = function() {
        return $"pos {x},{y}";   // 2026: template string; 2022: hex $ + string
    }
}

function Derived(_x) : TargetPosition(_x, 0) constructor {
    extra = true;
}

function make_thing(o = {}, cb = function() { return 0; }) {
    var local_fn = function() { return 1; };      // local closure: NO symbol
    thing.handler = function(_e) { return _e; };  // method 'handler'
    return o;
}

on_click = function() { return 7; };              // top-level method

global.session = { started : false };
global.session = { restarted : true };            // second assign: NOT re-indexed

var color  = $FF8800;                             // hex colour literal (2022)
var fake   = "function not_real() { enum Nope {A} }";
var closer = "}";                                 // brace inside string
var braces = "a{b}c";
