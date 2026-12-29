// How a refusal reaches the page. The API writes it, one sentence or several.
import { afterEach, expect, test, vi } from "vitest";
import { ApiError, api } from "./api";

const answers = (status: number, body: unknown) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status })));
const refusalOf = (asking: Promise<unknown>) => asking.then(() => null, (error: ApiError) => error);
afterEach(() => vi.unstubAllGlobals());

test("several problems arrive as several sentences, letter for letter", async () => {
  const detail = ["Wait between waves: a whole number of minutes from 2 to 60.", "Search time: a whole number of minutes from 10 to 240."];
  answers(422, { detail });
  const error = await refusalOf(api.changeRules(3, { wave_wait: "x" }));
  expect(error).toMatchObject({ status: 422, problems: detail, message: detail.join(" ") });
});

test("one sentence is one problem", async () => {
  answers(409, { detail: "The rules have changed since you looked." });
  expect(await refusalOf(api.rules())).toMatchObject({ status: 409, problems: ["The rules have changed since you looked."] });
});

test("a refusal nobody wrote for a person is not shown to one", async () => {
  answers(422, { detail: [{ loc: ["body", "version"], msg: "Input should be a valid integer" }] });
  expect((await refusalOf(api.rules()))?.problems).toEqual(["Something went wrong on our side. Try again."]);
});

test("a change names its version and only the rules it changes", async () => {
  answers(200, { version: 4, rules: [] });
  await api.changeRules(3, { offer_limit: null });
  expect(vi.mocked(fetch).mock.calls[0]).toEqual(["/api/rules", expect.objectContaining({
    method: "PUT", body: JSON.stringify({ version: 3, rules: { offer_limit: null } }),
  })]);
});
