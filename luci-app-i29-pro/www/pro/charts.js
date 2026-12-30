(function (w) {
  'use strict';

  var NS = 'http://www.w3.org/2000/svg';

  function drawGrid(svg, W, H, pad) {
    for (var g = 0; g <= 2; g++) {
      var y = pad + (H - 2 * pad) * g / 2;
      var ln = document.createElementNS(NS, 'line');
      ln.setAttribute('x1', '0'); ln.setAttribute('x2', String(W));
      ln.setAttribute('y1', y.toFixed(1)); ln.setAttribute('y2', y.toFixed(1));
      ln.setAttribute('stroke', 'currentColor'); ln.setAttribute('stroke-opacity', '0.11');
      if (g < 2) ln.setAttribute('stroke-dasharray', '3 3');
      ln.setAttribute('vector-effect', 'non-scaling-stroke');
      svg.appendChild(ln);
    }
  }

  function drawSpark(svgId, legId, series, minY, unit, tipId, ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, state = ctx.state, updateSparkHover = ctx.updateSparkHover;
    var svg = $(svgId), leg = $(legId);
    if (!svg || !leg) return;
    var vb = (svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.width) ? svg.viewBox.baseVal : null;
    var W = (vb && vb.width) || 420, H = (vb && vb.height) || 120, pad = 8, maxV = minY || 1;
    var maxLen = 0;
    series.forEach(function (s) {
      if (s.data.length > maxLen) maxLen = s.data.length;
      s.data.forEach(function (v) { if (v > maxV) maxV = v; });
    });
    var denom = Math.max(1, maxLen - 1);
    clearEl(svg); clearEl(leg);
    drawGrid(svg, W, H, pad);
    var scaleEl = $(svgId.replace('chart-', 'scale-'));
    if (scaleEl) {
      clearEl(scaleEl);
      var maxLbl = (maxV >= 10 ? Math.round(maxV) : Number(maxV.toFixed(1))) + (unit ? ' ' + unit : '');
      scaleEl.appendChild(ce('span', '', maxLbl));
      scaleEl.appendChild(ce('span', '', '0'));
    }
    var axisEl = $(svgId.replace('chart-', 'axis-'));
    if (axisEl) {
      clearEl(axisEl);
      var tsArr = state.hist.ts || [];
      var pad2 = function (n) { return (n < 10 ? '0' : '') + n; };
      var fmtHm = function (ms) {
        if (!ms) return '';
        var d = new Date(ms);
        return pad2(d.getHours()) + ':' + pad2(d.getMinutes());
      };
      if (tsArr.length >= 2) {
        axisEl.appendChild(ce('span', '', fmtHm(tsArr[0])));
        axisEl.appendChild(ce('span', '', fmtHm(tsArr[Math.floor((tsArr.length - 1) / 2)])));
        axisEl.appendChild(ce('span', '', fmtHm(tsArr[tsArr.length - 1])));
      }
    }
    series.forEach(function (s, sIdx) {
      if (s.data.length >= 2) {
        var coords = s.data.map(function (v, i) {
          var x = (i * W) / denom;
          var y = H - pad - ((v / maxV) * (H - 2 * pad));
          return [x.toFixed(1), y.toFixed(1)];
        });
        var pts = coords.map(function (p) { return p[0] + ',' + p[1]; }).join(' ');
        if (sIdx === 0) {
          var gradId = svgId + '-grad';
          var defs = document.createElementNS(NS, 'defs');
          var lg = document.createElementNS(NS, 'linearGradient');
          lg.setAttribute('id', gradId); lg.setAttribute('x1', '0'); lg.setAttribute('y1', '0');
          lg.setAttribute('x2', '0'); lg.setAttribute('y2', '1');
          var st0 = document.createElementNS(NS, 'stop');
          st0.setAttribute('offset', '0%'); st0.setAttribute('stop-color', s.color); st0.setAttribute('stop-opacity', '0.22');
          var st1 = document.createElementNS(NS, 'stop');
          st1.setAttribute('offset', '100%'); st1.setAttribute('stop-color', s.color); st1.setAttribute('stop-opacity', '0.01');
          lg.appendChild(st0); lg.appendChild(st1); defs.appendChild(lg); svg.appendChild(defs);
          var area = document.createElementNS(NS, 'polygon');
          area.setAttribute('fill', 'url(#' + gradId + ')');
          area.setAttribute('points', coords[0][0] + ',' + (H - pad) + ' ' + pts + ' ' + coords[coords.length - 1][0] + ',' + (H - pad));
          svg.appendChild(area);
        }
        var pl = document.createElementNS(NS, 'polyline');
        pl.setAttribute('fill', 'none'); pl.setAttribute('stroke', s.color);
        pl.setAttribute('stroke-width', '1.85'); pl.setAttribute('points', pts);
        pl.setAttribute('stroke-linecap', 'round'); pl.setAttribute('stroke-linejoin', 'round');
        pl.setAttribute('vector-effect', 'non-scaling-stroke');
        svg.appendChild(pl);
      }
      var it = ce('span', 'leg-item');
      var sw = ce('i', 'leg-sw'); sw.style.background = s.color;
      var last = s.data.length ? s.data[s.data.length - 1] : 0;
      it.appendChild(sw); it.appendChild(document.createTextNode(s.label + ': '));
      it.appendChild(ce('strong', '', last + (unit ? ' ' + unit : '')));
      leg.appendChild(it);
    });
    var hg = document.createElementNS(NS, 'g');
    hg.setAttribute('class', 'spark-hover');
    svg.appendChild(hg);
    state.charts[svgId] = { series: series, maxV: maxV, unit: unit, ts: state.hist.ts.slice(), W: W, H: H, pad: pad, denom: denom };
    if (tipId && state.hoverIdx[svgId] != null) updateSparkHover(svgId, tipId, state.hoverIdx[svgId]);
  }

  function renderClientSpark(mac, ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, t = ctx.t, state = ctx.state;
    var svg = $('cd-spark'), leg = $('cd-spark-leg');
    if (!svg || !leg) return;
    clearEl(svg); clearEl(leg);
    var hist = state.cliHist[String(mac || '').toLowerCase()] || [];
    var W = 420, H = 90, pad = 6;
    drawGrid(svg, W, H, pad);
    var last = hist.length ? hist[hist.length - 1] : null;
    if (hist.length >= 2) {
      var maxRate = 1;
      hist.forEach(function (p) { if (p.mbps > maxRate) maxRate = p.mbps; });
      var denom = hist.length - 1;
      var sigPts = hist.map(function (p, i) {
        var x = (i * W) / denom;
        var pct = Math.max(0, Math.min(1, (p.sig + 95) / 65));
        var y = H - pad - pct * (H - 2 * pad);
        return x.toFixed(1) + ',' + y.toFixed(1);
      }).join(' ');
      var ratePts = hist.map(function (p, i) {
        var x = (i * W) / denom;
        var y = H - pad - ((p.mbps / maxRate) * (H - 2 * pad));
        return x.toFixed(1) + ',' + y.toFixed(1);
      }).join(' ');
      var plSig = document.createElementNS(NS, 'polyline');
      plSig.setAttribute('fill', 'none'); plSig.setAttribute('stroke', '#10b981');
      plSig.setAttribute('stroke-width', '1.85'); plSig.setAttribute('points', sigPts);
      plSig.setAttribute('stroke-linecap', 'round'); plSig.setAttribute('stroke-linejoin', 'round');
      var plRate = document.createElementNS(NS, 'polyline');
      plRate.setAttribute('fill', 'none'); plRate.setAttribute('stroke', '#006fff');
      plRate.setAttribute('stroke-width', '1.85'); plRate.setAttribute('points', ratePts);
      plRate.setAttribute('stroke-linecap', 'round'); plRate.setAttribute('stroke-linejoin', 'round');
      svg.appendChild(plSig); svg.appendChild(plRate);
    }
    var it1 = ce('span', 'leg-item'); it1.appendChild(ce('i', 'leg-sw leg-sw-sig'));
    it1.appendChild(document.createTextNode(t('cd_spark_sig') + ': '));
    it1.appendChild(ce('strong', '', last ? (last.sig + ' dBm') : '—'));
    var it2 = ce('span', 'leg-item'); it2.appendChild(ce('i', 'leg-sw leg-sw-rate'));
    it2.appendChild(document.createTextNode(t('cd_spark_rate') + ': '));
    it2.appendChild(ce('strong', '', last ? (last.mbps.toFixed(1) + ' Mbps (' + hist.length + ')') : t('cd_spark_wait')));
    leg.appendChild(it1); leg.appendChild(it2);
  }

  function hydrateHistory(histList, force, state, maxHist) {
    if (histList && histList.samples) histList = histList.samples;
    if (!histList || histList.length < 2 || (!force && state.hist.temp.length >= 2)) return;
    if (force) state.hist = { ts: [], eth1: [], w5g: [], w24g: [], temp: [], cpu: [], gw_ms: [], wan_ms: [] };
    var slice = histList;
    if (slice.length > (maxHist + 1)) {
      var ds = [], step = (slice.length - 1) / maxHist;
      for (var k = 0; k <= maxHist; k++) ds.push(slice[Math.min(slice.length - 1, Math.round(k * step))]);
      slice = ds;
    }
    for (var i = 1; i < slice.length; i++) {
      var h1 = slice[i - 1], h2 = slice[i];
      var dt = Math.max(1, (h2.ts || 0) - (h1.ts || 0));
      var mbps = function (a, b) { return Number((Math.max(0, (b || 0) - (a || 0)) * 8 / (dt * 1e6)).toFixed(2)); };
      state.hist.ts.push((h2.ts || 0) * 1000);
      state.hist.eth1.push(mbps(h1.eth1, h2.eth1));
      state.hist.w5g.push(mbps(h1.w5g, h2.w5g));
      state.hist.w24g.push(mbps(h1.w24g, h2.w24g));
      state.hist.temp.push(h2.temp || 0);
      state.hist.cpu.push(h2.cpu || 0);
      state.hist.gw_ms.push(h2.gw_ms || 0);
      state.hist.wan_ms.push(h2.wan_ms || 0);
    }
    var last = slice[slice.length - 1];
    if (last && last.ts) {
      state.prevNet = { ts: last.ts * 1000, eth1: last.eth1 || 0, w5g: last.w5g || 0, w24g: last.w24g || 0 };
    }
  }

  function pushHistory(d, state, maxHist) {
    var now = Date.now(), nd = d.netdev || {};
    var eth1 = (nd.eth1 && (nd.eth1.rx_bytes + nd.eth1.tx_bytes)) || 0;
    var w5g = (nd['wlan2.1'] && (nd['wlan2.1'].rx_bytes + nd['wlan2.1'].tx_bytes)) || 0;
    var w24g = (nd['wlan0.1'] && (nd['wlan0.1'].rx_bytes + nd['wlan0.1'].tx_bytes)) || 0;
    if (state.prevNet && now > state.prevNet.ts) {
      var dt = (now - state.prevNet.ts) / 1000;
      if (dt < 1) {
        state.prevNet = { ts: now, eth1: eth1, w5g: w5g, w24g: w24g };
        return;
      }
      var mbps = function (a, b) { return Number((Math.max(0, a - b) * 8 / (dt * 1e6)).toFixed(2)); };
      state.hist.eth1.push(mbps(eth1, state.prevNet.eth1));
      state.hist.w5g.push(mbps(w5g, state.prevNet.w5g));
      state.hist.w24g.push(mbps(w24g, state.prevNet.w24g));
    } else if (state.prevNet) {
      state.prevNet = { ts: now, eth1: eth1, w5g: w5g, w24g: w24g };
      return;
    } else {
      state.hist.eth1.push(0); state.hist.w5g.push(0); state.hist.w24g.push(0);
    }
    state.hist.ts.push(now);
    state.hist.temp.push(d.thermal && d.thermal.temp_c != null ? d.thermal.temp_c : 0);
    state.hist.cpu.push(d.system && d.system.cpu_pct != null ? d.system.cpu_pct : 0);
    state.hist.gw_ms.push(d.ping && d.ping.gw_ok ? (d.ping.gw_rtt_ms || 0) : 0);
    state.hist.wan_ms.push(d.ping && d.ping.wan_ok ? (d.ping.wan_rtt_ms || 0) : 0);
    state.prevNet = { ts: now, eth1: eth1, w5g: w5g, w24g: w24g };
    ['ts', 'eth1', 'w5g', 'w24g', 'temp', 'cpu', 'gw_ms', 'wan_ms'].forEach(function (k) {
      if (state.hist[k].length > maxHist) state.hist[k].shift();
    });
  }

  function updateSparkHover(svgId, tipId, idx, ctx) {
    var $ = ctx.$, ce = ctx.ce, clearEl = ctx.clearEl, state = ctx.state;
    var svg = $(svgId), tip = $(tipId), ch = state.charts[svgId];
    if (!svg || !tip || !ch) return;
    var hg = svg.querySelector('.spark-hover');
    if (hg) clearEl(hg);
    var len = ch.series.reduce(function (m, s) { return Math.max(m, s.data.length); }, 0);
    if (idx == null || idx < 0 || idx >= len || len < 2) {
      tip.hidden = true;
      return;
    }
    var x = (idx * ch.W) / (ch.denom || 1);
    if (hg) {
      var ln = document.createElementNS(NS, 'line');
      ln.setAttribute('x1', x.toFixed(1)); ln.setAttribute('x2', x.toFixed(1));
      ln.setAttribute('y1', String(ch.pad)); ln.setAttribute('y2', String(ch.H - ch.pad));
      ln.setAttribute('stroke', 'currentColor'); ln.setAttribute('stroke-opacity', '0.35');
      ln.setAttribute('stroke-dasharray', '3 3');
      ln.setAttribute('vector-effect', 'non-scaling-stroke');
      hg.appendChild(ln);
    }
    clearEl(tip);
    var ts = ch.ts[idx];
    if (ts) tip.appendChild(ce('div', 'muted', new Date(ts).toLocaleTimeString()));
    ch.series.forEach(function (s) {
      if (idx >= s.data.length) return;
      var v = s.data[idx];
      if (hg) {
        var y = ch.H - ch.pad - ((v / ch.maxV) * (ch.H - 2 * ch.pad));
        var pt = document.createElementNS(NS, 'circle');
        pt.setAttribute('cx', x.toFixed(1)); pt.setAttribute('cy', y.toFixed(1));
        pt.setAttribute('r', '3.5'); pt.setAttribute('fill', s.color);
        hg.appendChild(pt);
      }
      tip.appendChild(ce('div', '', s.label + ': ' + v + (ch.unit ? ' ' + ch.unit : '')));
    });
    if (x > ch.W * 0.55) { tip.style.left = '8px'; tip.style.right = 'auto'; }
    else { tip.style.left = 'auto'; tip.style.right = '8px'; }
    tip.hidden = false;
  }

  function bindSparkHover(svgId, tipId, ctx) {
    var $ = ctx.$, state = ctx.state;
    var svg = $(svgId); if (!svg) return;
    svg.addEventListener('pointermove', function (e) {
      var ch = state.charts[svgId]; if (!ch) return;
      var len = ch.series.reduce(function (m, s) { return Math.max(m, s.data.length); }, 0);
      if (len < 2) return;
      var rect = svg.getBoundingClientRect();
      if (!rect.width) return;
      var idx = Math.round(((e.clientX - rect.left) / rect.width) * (ch.denom || 1));
      idx = Math.max(0, Math.min(len - 1, idx));
      state.hoverIdx[svgId] = idx;
      updateSparkHover(svgId, tipId, idx, ctx);
    });
    svg.addEventListener('pointerleave', function () {
      state.hoverIdx[svgId] = null;
      updateSparkHover(svgId, tipId, null, ctx);
    });
  }

  w.I29_CHARTS = {
    drawSpark: drawSpark,
    renderClientSpark: renderClientSpark,
    hydrateHistory: hydrateHistory,
    pushHistory: pushHistory,
    updateSparkHover: updateSparkHover,
    bindSparkHover: bindSparkHover
  };
})(window);
