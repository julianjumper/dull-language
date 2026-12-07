; Keywords
"fn" @keyword
"match" @keyword

; Operators
"=>" @operator

; Comments
(line_comment) @comment
(block_comment) @comment

; all identifiers are variables
(identifier) @variable

; function definitions without parameters
(function_item
  name: (identifier) @function)

; call expressions are lowercase functions
(call_expression
  function: (identifier) @function.call)

; constructors are identifiers starting with an uppercase letter
((identifier) @constructor
 (#match? @constructor "^[A-Z]"))

(type_identifier) @type
