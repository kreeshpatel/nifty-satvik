// Jest (jsdom) setup. react-router v7 needs TextEncoder/TextDecoder, which this jsdom does not provide.
import { TextEncoder, TextDecoder } from 'util';

if (typeof global.TextEncoder === 'undefined') global.TextEncoder = TextEncoder;
if (typeof global.TextDecoder === 'undefined') global.TextDecoder = TextDecoder;
