/* ==========================================================================
 * France 2027 — Bas les masques (french-elections)
 * Phase-0 Uniform Stylized Editorial SVG Portraits & Masked Medallions (D19/D39)
 * Attaches globally to window.FE_PORTRAITS (works over http:// and file://)
 * ========================================================================== */
(function (global) {
  "use strict";

  var INK = "#1F242D";
  var BG_PAPER = "#F2EDE3";
  var BG_RING = "#E4DCCE";

  function wrapSvg(inner, bg) {
    return (
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="120" height="120" role="img">' +
      '<rect width="120" height="120" fill="' +
      (bg || BG_PAPER) +
      '"/>' +
      '<circle cx="60" cy="60" r="56" fill="none" stroke="' +
      BG_RING +
      '" stroke-width="1.2" opacity="0.65"/>' +
      inner +
      "</svg>"
    );
  }

  function toDataUri(svg) {
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
  }

  // Helper building cohesive mid-century editorial bust portraits
  function buildPortrait(cfg) {
    var skin = cfg.skin || "#ECC7AD";
    var skinShade = cfg.skinShade || "#DBAD8E";
    var jacket = cfg.jacket || "#2B3A4E";
    var jacketShade = cfg.jacketShade || "#1F2B3B";
    var shirt = cfg.shirt || "#F8F6F1";
    var tie = cfg.tie || null;
    var facePath =
      cfg.facePath ||
      "M39 50 C39 32 81 32 81 50 C81 66 73 79 60 80 C47 79 39 66 39 50 Z";
    var faceShadePath =
      cfg.faceShadePath ||
      "M60 35 C74 35 81 42 81 50 C81 66 73 79 60 80 Z";

    var parts = [];

    // Back hair (behind ears/neck, e.g., shoulder-length or lush waves)
    if (cfg.hairBack) {
      parts.push(cfg.hairBack);
    }

    // Shoulders & tailored jacket
    parts.push(
      '<path d="M12 122 C16 96 33 88 48 86 L72 86 C87 88 104 96 108 122 Z" fill="' +
        jacket +
        '"/>'
    );
    // Right shoulder subtle print shadow
    parts.push(
      '<path d="M60 86 L72 86 C87 88 104 96 108 122 L60 122 Z" fill="' +
        jacketShade +
        '" opacity="0.45"/>'
    );

    // Shirt V-insert
    if (cfg.openCollar) {
      parts.push(
        '<path d="M46 86 L60 107 L74 86 Z" fill="' + shirt + '"/>'
      );
      parts.push(
        '<path d="M45 86 L53 98 L48 102 L40 90 Z" fill="' +
          shirt +
          '" stroke="' +
          INK +
          '" stroke-width="1" stroke-linejoin="round"/>' +
          '<path d="M75 86 L67 98 L72 102 L80 90 Z" fill="' +
          shirt +
          '" stroke="' +
          INK +
          '" stroke-width="1" stroke-linejoin="round"/>'
      );
    } else if (cfg.blouse) {
      parts.push(
        '<path d="M45 86 C51 98 69 98 75 86 L70 122 L50 122 Z" fill="' +
          shirt +
          '"/>'
      );
      // Tailored jacket lapels
      parts.push(
        '<path d="M45 86 L54 114 L43 108 L37 92 Z" fill="' +
          jacketShade +
          '"/>' +
          '<path d="M75 86 L66 114 L77 108 L83 92 Z" fill="' +
          jacketShade +
          '"/>'
      );
    } else {
      parts.push(
        '<path d="M47 86 L60 112 L73 86 Z" fill="' + shirt + '"/>'
      );
      if (tie) {
        parts.push(
          '<path d="M56.5 91 L63.5 91 L62 97 L58 97 Z" fill="' + tie + '"/>' +
            '<path d="M58 97 L62 97 L64 122 L56 122 Z" fill="' + tie + '"/>'
        );
      }
      // Crisp suit lapels
      parts.push(
        '<path d="M47 86 L55 113 L45 107 L39 92 Z" fill="' +
          jacketShade +
          '"/>' +
          '<path d="M73 86 L65 113 L75 107 L81 92 Z" fill="' +
          jacketShade +
          '"/>'
      );
    }

    // Neck & chin shadow
    parts.push(
      '<path d="M50 74 L70 74 L71 89 C66 94 54 94 49 89 Z" fill="' + skin + '"/>'
    );
    parts.push(
      '<path d="M50 75 C55 83 65 83 70 75 L70 81 C65 86 55 86 50 81 Z" fill="' +
        skinShade +
        '" opacity="0.72"/>'
    );

    // Ears
    parts.push(
      '<ellipse cx="38.5" cy="56" rx="3.8" ry="6.2" fill="' + skin + '"/>' +
        '<ellipse cx="81.5" cy="56" rx="3.8" ry="6.2" fill="' + skinShade + '"/>'
    );

    // Head base + subtle editorial half-tone shading
    parts.push('<path d="' + facePath + '" fill="' + skin + '"/>');
    parts.push(
      '<path d="' + faceShadePath + '" fill="' + skinShade + '" opacity="0.32"/>'
    );

    // Optional facial hair / beard (drawn cleanly over lower face)
    if (cfg.beard) {
      parts.push(cfg.beard);
    }

    // Editorial facial features (minimal, dignified, recognizable geometry)
    var browY = cfg.browY || 49;
    var browColor = cfg.browColor || cfg.hairColor || "#3D352E";
    parts.push(
      '<path d="M46 ' +
        browY +
        " Q51.5 " +
        (browY - 2.3) +
        " 56.5 " +
        (browY - 0.5) +
        '" fill="none" stroke="' +
        browColor +
        '" stroke-width="' +
        (cfg.browW || 2.1) +
        '" stroke-linecap="round"/>' +
        '<path d="M63.5 ' +
        (browY - 0.5) +
        " Q68.5 " +
        (browY - 2.3) +
        " 74 " +
        browY +
        '" fill="none" stroke="' +
        browColor +
        '" stroke-width="' +
        (cfg.browW || 2.1) +
        '" stroke-linecap="round"/>'
    );

    // Eyes
    var eyeY = cfg.eyeY || 54.5;
    parts.push(
      '<ellipse cx="51.2" cy="' +
        eyeY +
        '" rx="2.1" ry="2.2" fill="' +
        INK +
        '"/>' +
        '<ellipse cx="68.8" cy="' +
        eyeY +
        '" rx="2.1" ry="2.2" fill="' +
        INK +
        '"/>' +
        '<circle cx="51.9" cy="' +
        (eyeY - 0.7) +
        '" r="0.65" fill="#FFFFFF"/>' +
        '<circle cx="69.5" cy="' +
        (eyeY - 0.7) +
        '" r="0.65" fill="#FFFFFF"/>'
    );

    // Nose (clean editorial line)
    parts.push(
      '<path d="M60 ' +
        (eyeY + 0.5) +
        " L58.5 " +
        (eyeY + 8.5) +
        " Q60.5 " +
        (eyeY + 10) +
        " 62.2 " +
        (eyeY + 8.5) +
        '" fill="none" stroke="' +
        INK +
        '" stroke-width="1.35" stroke-linecap="round" opacity="0.65"/>'
    );

    // Subtle age / expression lines if specified
    if (cfg.lines) {
      parts.push(cfg.lines);
    }

    // Mouth (calm, neutral editorial expression)
    var mouthY = cfg.mouthY || 69.5;
    var mouthStroke = cfg.lipColor || INK;
    parts.push(
      '<path d="M53.5 ' +
        mouthY +
        " Q60 " +
        (mouthY + (cfg.smileCurve || 2.2)) +
        " 66.5 " +
        mouthY +
        '" fill="none" stroke="' +
        mouthStroke +
        '" stroke-width="' +
        (cfg.mouthW || 1.65) +
        '" stroke-linecap="round" opacity="0.82"/>'
    );

    // Glasses (if applicable)
    if (cfg.glasses) {
      parts.push(cfg.glasses);
    }

    // Front hair (primary silhouette)
    if (cfg.hairFront) {
      parts.push(cfg.hairFront);
    }

    // Clean editorial outer shoulder/head crispness accent
    return wrapSvg(parts.join(""));
  }

  var PORTRAIT_SVGS = {
    // 1. Jean-Luc Mélenchon — swept-back thick silver-white hair, mature warm features, open collar
    melenchon: buildPortrait({
      skin: "#ECC4A8",
      skinShade: "#D6A687",
      jacket: "#2D3642",
      jacketShade: "#202731",
      shirt: "#E6ECF2",
      openCollar: true,
      hairColor: "#C9CDD2",
      browColor: "#7E838A",
      browW: 2.3,
      facePath: "M38 51 C38 33 82 33 82 51 C82 67 74 80 60 81 C46 80 38 67 38 51 Z",
      lines:
        '<path d="M47 65 Q48.5 70 50.5 72" fill="none" stroke="#B68567" stroke-width="1" opacity="0.55"/>' +
        '<path d="M73 65 Q71.5 70 69.5 72" fill="none" stroke="#B68567" stroke-width="1" opacity="0.55"/>',
      hairBack:
        '<path d="M35 49 C33 34 45 20 61 20 C78 20 87 33 85 49 L81 55 L39 55 Z" fill="#D5D9DE"/>',
      hairFront:
        '<path d="M37 51 C36 39 42 26 57 23 C69 21 82 28 84 44 C84 48 82 52 80 54 C79 44 76 37 67 35 C58 33 49 36 43 42 C40 45 39 49 39 53 Z" fill="#E3E6EA" stroke="#9EA5AE" stroke-width="0.9"/>' +
        '<path d="M46 31 Q60 25 75 32" fill="none" stroke="#B4BAC2" stroke-width="1.3" stroke-linecap="round"/>'
    }),

    // 2. Marine Tondelier — warm honey-blonde wavy shoulder-length hair, tailored dark blazer
    tondelier: buildPortrait({
      skin: "#F2CFBA",
      skinShade: "#DFB59C",
      jacket: "#2A3E3F",
      jacketShade: "#1E2E2F",
      shirt: "#FAF7F0",
      blouse: true,
      hairColor: "#CFA25B",
      browColor: "#9D773E",
      browW: 1.7,
      lipColor: "#A55656",
      smileCurve: 2.6,
      facePath: "M41 51 C41 34 79 34 79 51 C79 65 71 78 60 79 C49 78 41 65 41 51 Z",
      hairBack:
        '<path d="M32 52 C30 31 44 19 60 19 C77 19 90 32 88 53 C87 68 90 83 84 95 L36 95 C30 83 33 68 32 52 Z" fill="#C4934C"/>',
      hairFront:
        '<path d="M37 52 C37 35 46 22 61 22 C75 22 83 34 83 52 C81 42 75 35 66 33 C59 32 51 35 46 40 C42 44 40 50 39 56 Z" fill="#DBB26B"/>' +
        '<path d="M34 55 C35 69 37 82 42 91" fill="none" stroke="#B1813E" stroke-width="1.3" stroke-linecap="round"/>' +
        '<path d="M85 55 C84 69 82 82 78 91" fill="none" stroke="#B1813E" stroke-width="1.3" stroke-linecap="round"/>'
    }),

    // 3. Raphaël Glucksmann — tousled dark chestnut wavy hair, trimmed beard/stubble, open shirt
    glucksmann: buildPortrait({
      skin: "#EBC5AA",
      skinShade: "#D6AA8C",
      jacket: "#263447",
      jacketShade: "#1B2534",
      shirt: "#F2F4F7",
      openCollar: true,
      hairColor: "#46352A",
      browColor: "#3D2E24",
      browW: 2.1,
      facePath: "M40 50 C40 33 80 33 80 50 C80 66 72 79 60 80 C48 79 40 66 40 50 Z",
      beard:
        '<path d="M41 58 C41 70 49 80 60 81 C71 80 79 70 79 58 L77 62 C74 71 67 76 60 76 C53 76 46 71 43 62 Z" fill="#5A4638" opacity="0.48"/>' +
        '<path d="M51 67 Q60 65 69 67 L68 74 Q60 77 52 74 Z" fill="#5A4638" opacity="0.28"/>',
      hairBack:
        '<path d="M35 49 C33 32 45 20 60 20 C76 20 86 32 84 49 L80 54 L40 54 Z" fill="#3D2E24"/>',
      hairFront:
        '<path d="M37 51 C36 36 45 22 61 22 C74 22 83 31 83 47 C80 40 75 35 66 34 C57 33 50 38 45 41 C41 44 39 48 39 53 Z" fill="#4E3B2E"/>' +
        '<path d="M46 31 Q57 25 71 30" fill="none" stroke="#695140" stroke-width="1.3" stroke-linecap="round"/>'
    }),

    // 4. Fabien Roussel — short salt-and-pepper hair, warm rounded jaw, collared shirt + slate jacket
    roussel: buildPortrait({
      skin: "#EDC6AA",
      skinShade: "#D7AA8B",
      jacket: "#36414D",
      jacketShade: "#27303A",
      shirt: "#F5F5F2",
      openCollar: true,
      hairColor: "#6B6E73",
      browColor: "#575A5E",
      browW: 2.0,
      smileCurve: 2.8,
      facePath: "M38 51 C38 33 82 33 82 51 C82 67 75 79 60 80 C45 79 38 67 38 51 Z",
      hairFront:
        '<path d="M38 49 C37 35 46 25 60 25 C74 25 83 35 82 49 C80 42 75 37 67 36 C61 35 55 37 49 38 C43 40 40 45 39 50 Z" fill="#757980"/>' +
        '<path d="M43 34 Q60 29 76 35" fill="none" stroke="#A7ACB3" stroke-width="1.4" stroke-linecap="round"/>'
    }),

    // 5. Gabriel Attal — youthful sculpted dark side-part hair, tailored navy suit & slim tie
    attal: buildPortrait({
      skin: "#F0CCB2",
      skinShade: "#DCBA9F",
      jacket: "#1F2E46",
      jacketShade: "#162133",
      shirt: "#FAF9F6",
      tie: "#3B4F6B",
      hairColor: "#3A2C22",
      browColor: "#3A2C22",
      browW: 1.9,
      facePath: "M41 51 C41 34 79 34 79 51 C79 66 71 78 60 79 C49 78 41 66 41 51 Z",
      hairBack:
        '<path d="M38 48 C37 31 47 21 62 21 C76 21 83 32 82 48 L79 52 L41 52 Z" fill="#32251C"/>',
      hairFront:
        '<path d="M39 50 C38 35 45 23 60 22 C73 21 82 30 81 47 C79 40 74 36 66 34 C57 32 48 35 43 41 C41 44 40 48 40 51 Z" fill="#463529"/>' +
        '<path d="M46 31 Q59 24 74 29" fill="none" stroke="#624C3D" stroke-width="1.3" stroke-linecap="round"/>'
    }),

    // 6. Édouard Philippe — short silver-grey hair & signature dignified two-tone graying/white beard
    philippe: buildPortrait({
      skin: "#ECC6AB",
      skinShade: "#D6AB8E",
      jacket: "#223044",
      jacketShade: "#172231",
      shirt: "#FAF9F5",
      tie: "#3C4C63",
      hairColor: "#8A9098",
      browColor: "#6F747C",
      browW: 2.0,
      facePath: "M39 50 C39 33 81 33 81 50 C81 67 73 80 60 81 C47 80 39 67 39 50 Z",
      beard:
        '<path d="M40 56 C40 70 48 81 60 82 C72 81 80 70 80 56 L77 60 C74 68 68 72 60 72 C52 72 46 68 43 60 Z" fill="#8C9199"/>' +
        '<path d="M43 66 C47 76 53 81 60 82 C67 81 73 76 77 66 C71 71 66 73 60 73 C54 73 49 71 43 66 Z" fill="#E9ECEF"/>' +
        '<path d="M51 66 Q60 64 69 66 Q65 69 60 69 Q55 69 51 66 Z" fill="#D5D9DF"/>',
      hairFront:
        '<path d="M39 48 C39 33 48 25 60 25 C72 25 81 33 81 48 C79 41 74 36 66 35 C58 34 50 35 45 38 C42 40 40 44 40 48 Z" fill="#90969E"/>' +
        '<path d="M45 33 Q60 28 74 33" fill="none" stroke="#C5CAD1" stroke-width="1.3" stroke-linecap="round"/>'
    }),

    // 7. Laurent Wauquiez — thick brushed-back salt-and-pepper hair, structured jaw, dark blazer
    wauquiez: buildPortrait({
      skin: "#ECC5AA",
      skinShade: "#D6A98B",
      jacket: "#263345",
      jacketShade: "#1B2533",
      shirt: "#F8F7F4",
      openCollar: true,
      hairColor: "#5C6066",
      browColor: "#4B4E54",
      browW: 2.2,
      facePath: "M39 50 C39 33 81 33 81 50 C81 66 74 79 60 80 C46 79 39 66 39 50 Z",
      hairBack:
        '<path d="M36 48 C35 30 46 20 60 20 C75 20 84 30 84 48 L80 53 L40 53 Z" fill="#52565C"/>',
      hairFront:
        '<path d="M38 49 C37 33 46 22 60 22 C74 22 83 32 82 49 C79 41 74 36 66 35 C57 34 48 36 43 40 C40 43 39 47 39 50 Z" fill="#6D727A"/>' +
        '<path d="M46 29 Q60 24 74 30" fill="none" stroke="#C4C9D0" stroke-width="2.1" stroke-linecap="round"/>'
    }),

    // 8. Bruno Retailleau — parted silver-white hair, distinctive slim rectangular glasses, charcoal suit
    retailleau: buildPortrait({
      skin: "#EFCBB1",
      skinShade: "#DAB092",
      jacket: "#2C323B",
      jacketShade: "#1E232A",
      shirt: "#FAF9F6",
      tie: "#3B4454",
      hairColor: "#CFD3D8",
      browColor: "#8A8F96",
      browW: 1.8,
      facePath: "M40 50 C40 34 80 34 80 50 C80 66 72 79 60 80 C48 79 40 66 40 50 Z",
      glasses:
        '<rect x="43.5" y="50.5" width="14.5" height="8.5" rx="2.2" fill="#FFFFFF" fill-opacity="0.16" stroke="#4D5562" stroke-width="1.45"/>' +
        '<rect x="62" y="50.5" width="14.5" height="8.5" rx="2.2" fill="#FFFFFF" fill-opacity="0.16" stroke="#4D5562" stroke-width="1.45"/>' +
        '<path d="M58 54.2 L62 54.2 M39.5 53.8 L43.5 53.8 M76.5 53.8 L80.5 53.8" stroke="#4D5562" stroke-width="1.35"/>',
      hairFront:
        '<path d="M39 49 C39 34 47 25 60 24 C73 24 81 33 81 49 C79 42 75 37 67 36 C59 35 51 36 45 40 C42 42 40 46 40 49 Z" fill="#D9DDE2" stroke="#A6ACB4" stroke-width="0.8"/>' +
        '<path d="M47 32 Q60 28 73 33" fill="none" stroke="#B6BCC4" stroke-width="1.2" stroke-linecap="round"/>'
    }),

    // 9. Marine Le Pen — iconic structured blonde chin-length layered bob, tailored dark blazer & light blouse
    lepen: buildPortrait({
      skin: "#F1CEB8",
      skinShade: "#DDB399",
      jacket: "#243146",
      jacketShade: "#192233",
      shirt: "#F7F4EE",
      blouse: true,
      hairColor: "#DEC078",
      browColor: "#9E8248",
      browW: 1.7,
      lipColor: "#A65A58",
      smileCurve: 1.9,
      facePath: "M40 50 C40 34 80 34 80 50 C80 66 72 78 60 79 C48 78 40 66 40 50 Z",
      hairBack:
        '<path d="M31 53 C30 31 43 19 60 19 C78 19 90 31 89 53 C88 67 85 78 78 85 L42 85 C35 78 32 67 31 53 Z" fill="#D2B164"/>',
      hairFront:
        '<path d="M35 54 C35 35 45 21 61 21 C76 21 85 34 85 54 C83 44 77 37 67 34 C59 32 50 35 44 41 C40 45 38 51 37 57 Z" fill="#E6CA85"/>' +
        '<path d="M36 52 C35 64 38 74 44 81" fill="none" stroke="#BA984C" stroke-width="1.3" stroke-linecap="round"/>' +
        '<path d="M84 52 C85 64 82 74 76 81" fill="none" stroke="#BA984C" stroke-width="1.3" stroke-linecap="round"/>'
    }),

    // 10. Éric Zemmour — high receding hairline with dark-grey sides, slim oval glasses, narrow angular face
    zemmour: buildPortrait({
      skin: "#EBC4A8",
      skinShade: "#D5A788",
      jacket: "#2B3038",
      jacketShade: "#1D2127",
      shirt: "#F7F6F2",
      tie: "#3B404A",
      hairColor: "#505358",
      browColor: "#46494E",
      browW: 1.9,
      facePath: "M42 50 C42 32 78 32 78 50 C78 66 70 79 60 80 C50 79 42 66 42 50 Z",
      glasses:
        '<ellipse cx="51" cy="54.5" rx="7.2" ry="4.6" fill="#FFFFFF" fill-opacity="0.14" stroke="#59606B" stroke-width="1.3"/>' +
        '<ellipse cx="69" cy="54.5" rx="7.2" ry="4.6" fill="#FFFFFF" fill-opacity="0.14" stroke="#59606B" stroke-width="1.3"/>' +
        '<path d="M58.2 54.3 L61.8 54.3 M41.5 54 L43.8 54 M76.2 54 L78.5 54" stroke="#59606B" stroke-width="1.2"/>',
      hairFront:
        '<path d="M40 50 C39 41 41 34 45 31 C44 37 43 43 43 50 Z" fill="#54585E"/>' +
        '<path d="M80 50 C81 41 79 34 75 31 C76 37 77 43 77 50 Z" fill="#54585E"/>' +
        '<path d="M47 32 Q60 28 73 32" fill="none" stroke="#7A7F86" stroke-width="1.4" stroke-linecap="round" opacity="0.5"/>'
    }),

    // 11. François Ruffin — relaxed tousled chestnut hair, casual slate overshirt over light tee
    ruffin: buildPortrait({
      skin: "#ECC5AA",
      skinShade: "#D7AA8D",
      jacket: "#3A495A",
      jacketShade: "#2A3644",
      shirt: "#F4F3EE",
      openCollar: true,
      hairColor: "#5B4333",
      browColor: "#4F3A2C",
      browW: 2.1,
      smileCurve: 2.5,
      facePath: "M40 51 C40 34 80 34 80 51 C80 66 72 79 60 80 C48 79 40 66 40 51 Z",
      hairBack:
        '<path d="M36 49 C35 32 45 21 60 21 C75 21 84 32 83 49 L79 53 L41 53 Z" fill="#4E392B"/>',
      hairFront:
        '<path d="M38 50 C38 35 46 23 60 23 C73 23 82 32 82 48 C78 41 73 36 65 36 C57 36 51 39 46 42 C42 44 40 48 39 51 Z" fill="#684D3B"/>' +
        '<path d="M48 35 Q56 32 63 36" fill="none" stroke="#4D3729" stroke-width="1.2" stroke-linecap="round"/>'
    }),

    // 12. Dominique de Villepin — unmistakable lush swept-back silver-white hair, sculpted features, navy suit
    villepin: buildPortrait({
      skin: "#EBC5AB",
      skinShade: "#D6A88A",
      jacket: "#1F2C40",
      jacketShade: "#151F2E",
      shirt: "#FAF9F6",
      tie: "#354257",
      hairColor: "#D8DCE0",
      browColor: "#8A8F97",
      browW: 2.0,
      facePath: "M40 50 C40 33 80 33 80 50 C80 67 71 80 60 81 C49 80 40 67 40 50 Z",
      hairBack:
        '<path d="M32 51 C30 30 43 17 60 17 C78 17 90 30 88 51 C87 58 84 62 81 64 L39 64 C36 62 33 58 32 51 Z" fill="#CFD4DA"/>',
      hairFront:
        '<path d="M35 51 C34 33 44 19 60 19 C76 19 86 33 85 51 C82 42 76 35 67 33 C59 31 50 34 44 39 C39 43 37 48 37 53 Z" fill="#E6E9ED" stroke="#A8AFB8" stroke-width="0.9"/>' +
        '<path d="M43 31 Q60 22 77 31" fill="none" stroke="#B6BDC6" stroke-width="1.5" stroke-linecap="round"/>' +
        '<path d="M40 40 Q48 32 58 30" fill="none" stroke="#C0C6CE" stroke-width="1.2" stroke-linecap="round"/>'
    })
  };

  var FALLBACK_PORTRAIT = buildPortrait({
    skin: "#DFD7CA",
    skinShade: "#C9BFB0",
    jacket: "#4A5568",
    jacketShade: "#333C4B",
    shirt: "#F7F5F0",
    openCollar: true,
    hairColor: "#6B7280",
    hairFront:
      '<path d="M40 48 C40 32 50 24 60 24 C70 24 80 32 80 48 C76 38 68 35 60 35 C52 35 44 38 40 48 Z" fill="#6B7280"/>'
  });

  function sanitizeLetter(letter) {
    var s = String(letter || "?").trim().toUpperCase();
    return s.slice(0, 2) || "?";
  }

  function getPortraitSvg(candidateId) {
    return PORTRAIT_SVGS[candidateId] || FALLBACK_PORTRAIT;
  }

  function getPortraitDataUri(candidateId) {
    return toDataUri(getPortraitSvg(candidateId));
  }

  function getMaskedSvg(maskedLetter, variant) {
    var letter = sanitizeLetter(maskedLetter);
    var v = variant || "light";

    if (v === "dark") {
      return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="120" height="120" role="img">' +
        '<rect width="120" height="120" fill="#0F172A"/>' +
        '<circle cx="60" cy="60" r="53" fill="none" stroke="#334155" stroke-width="1.4" stroke-dasharray="3 3"/>' +
        '<circle cx="60" cy="60" r="46" fill="#131E33" stroke="#38BDF8" stroke-opacity="0.35" stroke-width="1.2"/>' +
        // Precision crosshair micro-ticks
        '<path d="M60 10 L60 17 M60 103 L60 110 M10 60 L17 60 M103 60 L110 60" stroke="#64748B" stroke-width="1.2"/>' +
        // Minimalist geometric blind-audit mask visor
        '<path d="M26 42 C34 34 49 35 60 40 C71 35 86 34 94 42 C95 52 88 60 76 60 C68 60 63 56 60 52 C57 56 52 60 44 60 C32 60 25 52 26 42 Z" fill="#1E293B" stroke="#38BDF8" stroke-width="1.5"/>' +
        '<ellipse cx="44" cy="48" rx="7.5" ry="4.2" fill="#0F172A" stroke="#38BDF8" stroke-opacity="0.7" stroke-width="1.1"/>' +
        '<ellipse cx="76" cy="48" rx="7.5" ry="4.2" fill="#0F172A" stroke="#38BDF8" stroke-opacity="0.7" stroke-width="1.1"/>' +
        // Neutral blind ID letter
        '<text x="60" y="92" text-anchor="middle" font-family="JetBrains Mono, ui-monospace, SFMono-Regular, Menlo, monospace" font-size="29" font-weight="700" fill="#F1F5F9" letter-spacing="1">' +
        letter +
        "</text>" +
        "</svg>"
      );
    }

    if (v === "theatrical") {
      return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="120" height="120" role="img">' +
        '<rect width="120" height="120" fill="#141526"/>' +
        // Subtle Art-Deco radial stage rays
        '<g stroke="#D99B26" stroke-opacity="0.22" stroke-width="1">' +
        '<line x1="60" y1="60" x2="60" y2="8"/><line x1="60" y1="60" x2="97" y2="23"/>' +
        '<line x1="60" y1="60" x2="112" y2="60"/><line x1="60" y1="60" x2="97" y2="97"/>' +
        '<line x1="60" y1="60" x2="60" y2="112"/><line x1="60" y1="60" x2="23" y2="97"/>' +
        '<line x1="60" y1="60" x2="8" y2="60"/><line x1="60" y1="60" x2="23" y2="23"/>' +
        "</g>" +
        '<circle cx="60" cy="60" r="52" fill="none" stroke="#D99B26" stroke-width="1.6"/>' +
        '<circle cx="60" cy="60" r="47" fill="none" stroke="#D99B26" stroke-opacity="0.45" stroke-width="0.9"/>' +
        // Theatrical Venetian domino half-mask in burnished gold & ivory
        '<path d="M23 41 C31 30 48 31 60 39 C72 31 89 30 97 41 C98 53 89 62 76 61 C68 61 63 56 60 51 C57 56 52 61 44 61 C31 62 22 53 23 41 Z" fill="#F6F1E7" stroke="#D99B26" stroke-width="1.8"/>' +
        '<path d="M35 46 Q44 41 52 46 Q44 52 35 46 Z" fill="#141526"/>' +
        '<path d="M68 46 Q76 41 85 46 Q76 52 68 46 Z" fill="#141526"/>' +
        '<path d="M60 39 L60 49" stroke="#D99B26" stroke-width="1.3"/>' +
        // Bold editorial serif letter
        '<text x="60" y="94" text-anchor="middle" font-family="Fraunces, Georgia, Times New Roman, serif" font-size="31" font-weight="700" fill="#F6F1E7">' +
        letter +
        "</text>" +
        "</svg>"
      );
    }

    // Default: "light" editorial paper medallion
    return (
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120" width="120" height="120" role="img">' +
      '<rect width="120" height="120" fill="#F4F0E6"/>' +
      '<circle cx="60" cy="60" r="52" fill="none" stroke="#C9C1B2" stroke-width="1.2"/>' +
      '<circle cx="60" cy="60" r="47" fill="#ECE6D9" stroke="#D8D1C3" stroke-width="1"/>' +
      // Refined editorial domino half-mask silhouette
      '<path d="M26 42 C34 33 49 34 60 40 C71 34 86 33 94 42 C95 52 87 60 76 60 C68 60 63 55 60 51 C57 55 52 60 44 60 C33 60 25 52 26 42 Z" fill="#232B38"/>' +
      '<ellipse cx="44" cy="47.5" rx="7.2" ry="3.8" fill="#F4F0E6"/>' +
      '<ellipse cx="76" cy="47.5" rx="7.2" ry="3.8" fill="#F4F0E6"/>' +
      // Crisp editorial letter
      '<text x="60" y="93" text-anchor="middle" font-family="Newsreader, Georgia, Times New Roman, serif" font-size="30" font-weight="700" fill="#1F242D">' +
      letter +
      "</text>" +
      "</svg>"
    );
  }

  function getMaskedDataUri(maskedLetter, variant) {
    return toDataUri(getMaskedSvg(maskedLetter, variant));
  }

  global.FE_PORTRAITS = {
    getPortraitSvg: getPortraitSvg,
    getPortraitDataUri: getPortraitDataUri,
    getMaskedSvg: getMaskedSvg,
    getMaskedDataUri: getMaskedDataUri
  };
})(window);
