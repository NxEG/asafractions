/* As A Fraction — client-side math. No network calls, no tracking. */
(function () {
  "use strict";

  function gcd(a, b) { a = a < 0n ? -a : a; b = b < 0n ? -b : b; while (b) { var t = a % b; a = b; b = t; } return a; }

  // Parse a decimal string exactly into [numerator, denominator] BigInts.
  // Handles "0.375", "-1.5", "3", ".75", "2.0".
  function parseDecimal(raw) {
    var s = String(raw).trim().replace(/\s+/g, "").replace(/,/g, "");
    if (!s) return { error: "Type a decimal number first." };
    var neg = false;
    if (s[0] === "+" || s[0] === "-") { neg = s[0] === "-"; s = s.slice(1); }
    if (!/^\d*\.?\d*$/.test(s) || s === "" || s === ".") return { error: "That is not a decimal number. Use digits and one decimal point, like 0.375." };
    var parts = s.split(".");
    var whole = parts[0] || "0";
    var frac = parts[1] || "";
    if (frac.length > 24) return { error: "Too many decimal places. Up to 24 digits after the point." };
    var num = BigInt(whole + frac);
    var den = 10n ** BigInt(frac.length);
    if (neg) num = -num;
    var g = gcd(num, den) || 1n;
    return { num: num, den: den, snum: num / g, sden: den / g, places: frac.length, neg: neg };
  }

  function fracHTML(n, d) {
    return '<span class="frac frac-lg"><span>' + n + '</span><span class="bar"></span><span>' + d + '</span></span>';
  }

  function toMixed(n, d) {
    if (d === 1n) return String(n);
    var neg = n < 0n; if (neg) n = -n;
    var w = n / d, r = n % d;
    if (w === 0n) return (neg ? "-" : "") + r + "/" + d;
    return (neg ? "-" : "") + w + " " + r + "/" + d;
  }

  function convertDecimal(input, out) {
    var r = parseDecimal(input.value);
    if (r.error) { out.innerHTML = '<div class="res-note">' + r.error + "</div>"; return; }
    var g = gcd(r.num, r.den) || 1n;
    var pct = Number(r.num) / Number(r.den) * 100;
    var steps = [];
    steps.push("Step 1  " + input.value.trim() + " / 1");
    steps.push(r.places === 0
      ? "Step 2  no digits after the point, so the denominator stays 1 = " + r.num + "/" + r.den
      : "Step 2  " + r.places + " decimal place" + (r.places === 1 ? "" : "s") + " -> multiply top and bottom by 10^" + r.places + " = " + r.num + "/" + r.den);
    steps.push("Step 3  divide top and bottom by " + g + " = " + r.snum + "/" + r.sden);
    out.innerHTML =
      '<div class="res-main">' + fracHTML(r.snum, r.sden) +
      '<div class="res-note"><b>' + input.value.trim() + '</b> as a fraction is <b>' + r.snum + "/" + r.sden + "</b> in simplest form" +
      (r.sden !== 1n && toMixed(r.snum, r.sden) !== r.snum + "/" + r.sden ? ", or " + toMixed(r.snum, r.sden) + " as a mixed number" : "") +
      ". As a percentage: " + (Math.round(pct * 10000) / 10000) + "%." +
      (r.places === 0 ? " A whole number is a fraction with 1 on the bottom." : "") + "</div></div>" +
      '<div class="res-steps">' + steps.join("\n") + "</div>";
  }

  function convertFraction(a, b, out) {
    var aRaw = String(a.value).trim(), bRaw = String(b.value).trim();
    if (aRaw === "" || bRaw === "") { out.innerHTML = '<div class="res-note">Type a numerator and a denominator.</div>'; return; }
    var an = parseInt(aRaw.replace(/[^\d-]/g, ""), 10);
    var bn = parseInt(bRaw.replace(/[^\d-]/g, ""), 10);
    if (isNaN(an) || isNaN(bn)) { out.innerHTML = '<div class="res-note">Use whole numbers for the numerator and the denominator.</div>'; return; }
    if (bn === 0) { out.innerHTML = '<div class="res-note">A fraction cannot have 0 on the bottom: division by zero has no answer.</div>'; return; }
    // long division, 24 digits max
    var num = Math.abs(an), den = Math.abs(bn), sign = (an < 0) !== (bn < 0) ? "-" : "";
    var whole = Math.floor(num / den), rem = num % den;
    var digits = "", seen = {}, cycleStart = -1, i = 0;
    while (rem !== 0 && i < 24) {
      if (seen[rem] !== undefined) { cycleStart = seen[rem]; break; }
      seen[rem] = i;
      rem *= 10;
      digits += Math.floor(rem / den);
      rem = rem % den;
      i++;
    }
    var dec;
    if (rem === 0 && cycleStart === -1) dec = sign + whole + (digits ? "." + digits : "");
    else if (cycleStart >= 0) dec = sign + whole + "." + digits.slice(0, cycleStart) + "(" + digits.slice(cycleStart) + ")\u2026";
    else dec = sign + whole + "." + digits + "\u2026";
    var terminating = rem === 0;
    out.innerHTML =
      '<div class="res-main">' + fracHTML(an, bn) +
      '<div class="res-note"><b>' + an + "/" + bn + "</b> as a decimal is <b>" + dec + "</b>. " +
      (terminating ? "The division ends exactly, so this is a terminating decimal." : "The division repeats, so the decimal never ends.") +
      " As a percentage: " + (Math.round((an / bn) * 1000000) / 10000) + "%.</div></div>" +
      '<div class="res-steps">Step 1  divide ' + num + " by " + den + " -> " + whole + " remainder " + (num % den) +
      "\nStep 2  carry the remainder down and divide again" +
      (terminating ? "\nStep 3  remainder reaches 0, so the decimal stops" : "\nStep 3  a remainder repeats, so the digits repeat from there") + "</div>";
  }

  function simplify(n, d, out) {
    var nRaw = String(n.value).trim(), dRaw = String(d.value).trim();
    if (nRaw === "" || dRaw === "") { out.innerHTML = '<div class="res-note">Type a numerator and a denominator.</div>'; return; }
    var a = parseInt(nRaw.replace(/[^\d-]/g, ""), 10);
    var b = parseInt(dRaw.replace(/[^\d-]/g, ""), 10);
    if (isNaN(a) || isNaN(b)) { out.innerHTML = '<div class="res-note">Use whole numbers for the numerator and the denominator.</div>'; return; }
    if (b === 0) { out.innerHTML = '<div class="res-note">A fraction cannot have 0 on the bottom: division by zero has no answer.</div>'; return; }
    if (a === 0) { out.innerHTML = '<div class="res-note"><b>0/' + b + '</b> is 0: no parts out of ' + b + ' is nothing.</div>'; return; }
    var g = (function (x, y) { x = Math.abs(x); y = Math.abs(y); while (y) { var t = x % y; x = y; y = t; } return x; })(a, b) || 1;
    out.innerHTML = '<div class="res-main">' + fracHTML(a / g, b / g) +
      '<div class="res-note"><b>' + a + "/" + b + "</b> in lowest terms is <b>" + (a / g) + "/" + (b / g) + "</b>. " +
      (g === 1 ? "The numerator and denominator share no common factor other than 1, so the fraction is already as simple as it gets." : "Both numbers divide by " + g + ".") +
      "</div></div>";
  }

  function wire(id, fn) {
    var root = document.getElementById(id);
    if (!root) return;
    var btn = root.querySelector("[data-go]");
    var out = root.querySelector("[data-out]");
    var inputs = root.querySelectorAll("input");
    if (btn) btn.addEventListener("click", function () { fn.apply(null, Array.prototype.slice.call(inputs).concat([out])); });
    Array.prototype.forEach.call(inputs, function (el) {
      el.addEventListener("keydown", function (e) { if (e.key === "Enter") { e.preventDefault(); if (btn) btn.click(); } });
    });
    if (root.getAttribute("data-run") === "1") { fn.apply(null, Array.prototype.slice.call(inputs).concat([out])); }
  }

  document.addEventListener("DOMContentLoaded", function () {
    wire("tool-decimal", convertDecimal);
    wire("tool-fraction", convertFraction);
    wire("tool-simplify", simplify);
    var burger = document.querySelector(".burger");
    var mnav = document.querySelector(".mobile-nav");
    if (burger && mnav) burger.addEventListener("click", function () { mnav.classList.toggle("open"); });
  });
})();
