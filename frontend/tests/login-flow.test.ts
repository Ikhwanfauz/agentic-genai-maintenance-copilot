import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import ts from "typescript";
import { loginResult } from "../lib/login-flow.ts";

test("login understands sign-in and MFA without reading a token or accepting a redirect", () => {
  assert.deepEqual(loginResult("sign-in/email", 200, { ok: true, twoFactorRedirect: true }), { kind: "challenge" });
  assert.deepEqual(loginResult("sign-in/email", 200, { ok: true, redirect: "https://other.invalid" }), { kind: "refresh" });
  assert.deepEqual(loginResult("two-factor/verify-totp", 200, { ok: true }), { kind: "refresh" });
  assert.deepEqual(loginResult("sign-out", 200, { ok: true }), { kind: "refresh" });
});

test("login distinguishes safe failures and accepts only intentional enrollment material", () => {
  const invalid = loginResult("sign-in/email", 401, { detail: "internal diagnostic" });
  const down = loginResult("sign-in/email", 400, { detail: "Authentication request could not be completed." });
  assert.equal(invalid.kind, "error");
  assert.equal(down.kind, "error");
  assert.notDeepEqual(invalid, down);
  assert.ok(!JSON.stringify(invalid).includes("internal diagnostic"));
  assert.equal(loginResult("two-factor/enable", 200, { totpURI: "https://other.invalid" }).kind, "error");
  assert.deepEqual(loginResult("two-factor/enable", 200, { totpURI: "otpauth://totp/Demo?secret=ABCDEF" }),
    { kind: "enroll", key: "ABCDEF" });
});

test("all account forms fail closed before hydration and have a same-origin POST fallback", () => {
  const source = ts.createSourceFile("login-form.tsx",
    readFileSync(new URL("../components/login-form.tsx", import.meta.url), "utf8"),
    ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);

  function attribute(element: ts.JsxOpeningLikeElement, name: string) {
    return element.attributes.properties.find((property): property is ts.JsxAttribute =>
      ts.isJsxAttribute(property) && property.name.getText(source) === name)?.initializer?.getText(source);
  }

  const forms = new Map<string | undefined, string[]>();
  function visit(node: ts.Node) {
    if (ts.isJsxElement(node) && node.openingElement.tagName.getText(source) === "form") {
      const form = node.openingElement;
      assert.equal(attribute(form, "method"), '"post"');
      assert.equal(attribute(form, "action"), '"/login"');
      const fields: string[] = [];
      function checkControl(child: ts.Node) {
        if (ts.isJsxOpeningElement(child) || ts.isJsxSelfClosingElement(child)) {
          const tag = child.tagName.getText(source);
          if (tag === "input") {
            assert.equal(attribute(child, "disabled"), "{!interactive}");
            fields.push(attribute(child, "name") ?? "");
          }
          if (tag === "button") assert.equal(attribute(child, "disabled"), "{!interactive || Boolean(busy)}");
        }
        ts.forEachChild(child, checkControl);
      }
      node.children.forEach(checkControl);
      const handler = attribute(form, "onSubmit");
      assert.ok(!forms.has(handler));
      forms.set(handler, fields);
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
  assert.deepEqual(forms, new Map([
    ['{event => submit(event, "sign-in/email")}', ['"email"', '"password"']],
    ['{event => submit(event, "two-factor/enable")}', ['"password"']],
    ['{event => submit(event, "two-factor/verify-totp")}', ['"code"']],
    ['{event => submit(event, "sign-out")}', []],
  ]));
});
