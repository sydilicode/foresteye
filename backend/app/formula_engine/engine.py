import ast
import operator
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, DecimalException
from typing import Any


class FormulaEngine:
    """材积公式预留解释器。只允许数值、变量和白名单算术节点，不使用 eval。"""

    binary_operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Pow: operator.pow,
    }
    unary_operators = {ast.UAdd: operator.pos, ast.USub: operator.neg}
    rounding_rules = {
        "none": None,
        "decimal_3": (Decimal("0.001"), ROUND_HALF_UP),
        "decimal_4": (Decimal("0.0001"), ROUND_HALF_UP),
        "decimal_6": (Decimal("0.000001"), ROUND_HALF_EVEN),
    }

    def validate(self, expression: str, allowed_variables: set[str]) -> None:
        if not expression.strip() or len(expression) > 500:
            raise ValueError("公式表达式不能为空且不能超过 500 个字符")
        if not allowed_variables or any(not name.isidentifier() for name in allowed_variables):
            raise ValueError("公式变量必须是有效标识符")
        try:
            tree = ast.parse(expression, mode="eval")
        except SyntaxError as exc:
            raise ValueError("公式表达式语法错误") from exc
        if sum(1 for _ in ast.walk(tree)) > 100:
            raise ValueError("公式表达式过于复杂")
        allowed_nodes = (
            ast.Expression,
            ast.BinOp,
            ast.UnaryOp,
            ast.Name,
            ast.Load,
            ast.Constant,
            *self.binary_operators,
            *self.unary_operators,
        )
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id not in allowed_variables:
                raise ValueError(f"公式包含未声明变量：{node.id}")
            if isinstance(node, ast.Call | ast.Attribute | ast.Subscript | ast.Lambda):
                raise ValueError("公式不允许函数调用、属性访问或下标访问")
            if isinstance(node, ast.BinOp) and type(node.op) not in self.binary_operators:
                raise ValueError("公式包含不支持的二元运算符")
            if isinstance(node, ast.UnaryOp) and type(node.op) not in self.unary_operators:
                raise ValueError("公式包含不支持的一元运算符")
            if isinstance(node, ast.Constant) and (
                isinstance(node.value, bool) or not isinstance(node.value, int | float)
            ):
                raise ValueError("公式常量只能是数值")
            if not isinstance(node, allowed_nodes):
                raise ValueError(f"公式包含不允许的语法：{type(node).__name__}")

    def calculate(self, expression: str, variables: dict[str, Any]) -> Decimal:
        self.validate(expression, set(variables))
        try:
            normalized = {key: Decimal(str(value)) for key, value in variables.items()}
            tree = ast.parse(expression, mode="eval")
            result = self._evaluate(tree.body, normalized)
        except (DecimalException, ZeroDivisionError, OverflowError, ValueError) as exc:
            raise ValueError("公式计算失败，请检查输入值、除数和指数") from exc
        if not result.is_finite():
            raise ValueError("公式计算结果不是有限数值")
        return result

    def round_result(self, value: Decimal, rule: str) -> Decimal:
        normalized_rule = rule or "none"
        if normalized_rule not in self.rounding_rules:
            raise ValueError("不支持的舍入规则")
        config = self.rounding_rules[normalized_rule]
        return value if config is None else value.quantize(config[0], rounding=config[1])

    def _evaluate(self, node: ast.AST, variables: dict[str, Decimal]) -> Decimal:
        if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
            return Decimal(str(node.value))
        if isinstance(node, ast.Name):
            return variables[node.id]
        if isinstance(node, ast.BinOp):
            left = self._evaluate(node.left, variables)
            right = self._evaluate(node.right, variables)
            if isinstance(node.op, ast.Pow) and (right < -10 or right > 10):
                raise ValueError("公式指数必须在 -10 到 10 之间")
            return Decimal(str(self.binary_operators[type(node.op)](left, right)))
        if isinstance(node, ast.UnaryOp):
            return self.unary_operators[type(node.op)](self._evaluate(node.operand, variables))
        raise ValueError("公式节点无法计算")
