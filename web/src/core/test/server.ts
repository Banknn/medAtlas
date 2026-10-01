import { setupServer } from "msw/node";

/** Network-level API mock for tests. Tests add handlers with server.use(...). */
export const server = setupServer();
export const API_ORIGIN = "http://api.test";
