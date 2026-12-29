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

  w.I29_CHARTS = {
    drawSpark: drawSpark,
    renderClientSpark: renderClientSpark
  };
})(window);
