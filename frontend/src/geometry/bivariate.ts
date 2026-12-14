type Interval = readonly [number, number];
export type BivariateDefinition = {
  version: 1;
  expression: string;
  domain: { x: Interval; y: Interval };
  parameters: Record<string, number>;
};

type Evaluator = (x: number, y: number) => number | null;
const functions = new Map<string, (a: number) => number>([
  ["sin", Math.sin], ["cos", Math.cos], ["tan", Math.tan], ["exp", Math.exp],
  ["ln", Math.log], ["log", Math.log], ["sqrt", Math.sqrt], ["abs", Math.abs],
]);
const operators = new Map<string, [number, (a: number, b: number) => number]>([
  ["+", [1, (a, b) => a + b]], ["-", [1, (a, b) => a - b]],
  ["*", [2, (a, b) => a * b]], ["/", [2, (a, b) => a / b]],
  ["^", [4, (a, b) => a ** b]],
]);

function record(value: unknown): value is Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const proto = Object.getPrototypeOf(value);
  return proto === Object.prototype || proto === null;
}

function interval(value: unknown): value is Interval {
  return Array.isArray(value) && value.length === 2 &&
    Number.isFinite(value[0]) && Number.isFinite(value[1]) &&
    value[0] < value[1] && Number.isFinite(value[1] - value[0]);
}

function tokenize(source: string): string[] {
  if (source.length > 1024 || (source.length > 512 && [...source].length > 512)) throw new Error("complexity_limit");
  const pattern = /[ \t\r\n]+|[a-z][a-z0-9_]*|\d+\.?\d*|\.\d+|[-+*/^()]/y;
  const tokens: string[] = [];
  while (pattern.lastIndex < source.length) {
    const match = pattern.exec(source);
    if (!match) throw new Error("invalid_expression");
    if (!match[0].trim()) continue;
    tokens.push(match[0]);
    if (tokens.length > 128) throw new Error("complexity_limit");
  }
  return tokens;
}

function parse(tokens: string[], symbols: Map<string, Evaluator>): Evaluator {
  let index = 0;

  function primary(): Evaluator {
    const token = tokens[index++];
    if (!token) throw new Error("invalid_expression");
    if (token === "+" || token === "-") {
      // Unary signs bind less tightly than powers but more tightly than products.
      const operand = expression(3);
      return (x, y) => {
        const value = operand(x, y);
        return value === null || token === "+" ? value : -value;
      };
    }
    const fn = functions.get(token);
    if (token === "(" || fn) {
      if (fn && tokens[index++] !== "(") throw new Error("invalid_expression");
      const arg = expression(1);
      if (tokens[index++] !== ")") throw new Error("invalid_expression");
      if (!fn) return arg;
      return (x, y) => {
        const value = arg(x, y);
        if (value === null) return null;
        const result = fn(value);
        return Number.isFinite(result) ? result : null;
      };
    }
    const symbol = symbols.get(token);
    if (symbol) return symbol;
    const value = Number(token);
    if (!Number.isFinite(value)) throw new Error("invalid_expression");
    return () => value;
  }

  function expression(minPrecedence: number): Evaluator {
    let node = primary();
    while (index < tokens.length) {
      const token = tokens[index];
      const operator = operators.get(token);
      if (!operator || operator[0] < minPrecedence) break;
      index++;
      const [precedence, apply] = operator;
      const left = node;
      const right = expression(token === "^" ? precedence : precedence + 1);
      node = (x, y) => {
        const a = left(x, y);
        const b = right(x, y);
        if (a === null || b === null) return null;
        const result = apply(a, b);
        return Number.isFinite(result) ? result : null;
      };
    }
    return node;
  }

  const evaluate = expression(1);
  if (index !== tokens.length) throw new Error("invalid_expression");
  return evaluate;
}

export function compileBivariate(input: unknown): Evaluator {
  if (!record(input) || Object.keys(input).length !== 4 || input.version !== 1 ||
      typeof input.expression !== "string" || !record(input.domain) ||
      Object.keys(input.domain).length !== 2 ||
      !interval(input.domain.x) || !interval(input.domain.y) ||
      !record(input.parameters) || Object.keys(input.parameters).length > 16) {
    throw new Error("invalid_definition");
  }
  const [xmin, xmax] = input.domain.x;
  const [ymin, ymax] = input.domain.y;
  const symbols = new Map<string, Evaluator>([
    ["x", x => x], ["y", (_, y) => y], ["pi", () => Math.PI], ["e", () => Math.E],
  ]);
  for (const [name, value] of Object.entries(input.parameters)) {
    if (!/^[a-z][a-z0-9_]{0,31}$/.test(name) || symbols.has(name) || functions.has(name) ||
        typeof value !== "number" || !Number.isFinite(value)) {
      throw new Error("invalid_definition");
    }
    symbols.set(name, () => value);
  }
  const evaluate = parse(tokenize(input.expression), symbols);
  return (x, y) => {
    if (!Number.isFinite(x) || !Number.isFinite(y) ||
        x < xmin || x > xmax || y < ymin || y > ymax) return null;
    return evaluate(x, y);
  };
}

export function sampleCount(nx: number, ny: number): number {
  if (!Number.isInteger(nx) || !Number.isInteger(ny) ||
      nx < 2 || ny < 2 || nx > 1024 || ny > 1024 || nx * ny > 65536) {
    throw new Error("invalid_resolution");
  }
  return nx * ny;
}
