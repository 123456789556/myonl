/* 由 tools/sync_release_notes.py 从 docs/CHANGELOG.md 生成；每次发版后重跑，别手改。 */
(function () {
  var NOTES = [
  {
    "version": "001.000.000.007",
    "date": "2026-12-02",
    "items": [
      {
        "t": "外观页按作品真实画布预览",
        "d": "预览不再把 16:9 的舞台硬塞进竖屏手机框，也不会拿第一张背景冒充当前首屏；现在读当前剧本第一屏的背景、台词和选项，对话框与快捷栏的透明度按真实值显示。"
      },
      {
        "t": "对话框位置改成二维方向盘",
        "d": "可拖动、可直接填数字、可归中；电脑端是整页布局，手机横屏是 2×5 卡片，640/700 宽拉满预览时摘要也不再截字。"
      },
      {
        "t": "保存与二次打开收口",
        "d": "保存成功才收页，失败会停在页面上说明原因；连着打开两次不再灰屏，也不会留下旧图或空白。"
      },
      {
        "t": "手机横竖屏重新排过",
        "d": "横屏场景表单让出宽度，长作品名不再压住右侧按钮，保存状态回到状态栏；素材详情改成底部抽屉，去掉右上角关闭叉，点空白或向下拖过阈值都能关；导出页只保留一个主操作，ZIP / APK 降到次级，备份与导入收成一行。"
      },
      {
        "t": "灰屏、卡死、必须强退的路径补了硬边界",
        "d": "外观配置、台词、预览三个接口都加了超时与取消：后端不响应时，手机可见的画布上直接显示“读取超时 / 预览超时”，页面仍能关闭。连续拖滑杆时旧响应不再覆盖新帧，关闭页面会取消当前预览和待触发定时器。安卓保存/分享把 base64 解码和写文件移出 UI 线程，单次上限从 64 MB 收到 24 MB；返回键 900 ms 内没等到 JS 回调也会退出，第二次按直接结束，退出时真正销毁 WebView。"
      }
    ],
    "current": true
  },
  {
    "version": "001.000.000.002",
    "date": "2026-11-29",
    "items": [
      {
        "t": "",
        "d": "README、手机端编游戏、engine_spec、插件开发指南、快速上手、产品说明书统一：手机端 @plug 走播放器 JS 注册表，内置 toast / shake / flash，其他名字可用 MYONLRegisterPlugin 注册；桌面 Python 插件只在电脑运行时加载，不进成品。"
      },
      {
        "t": "",
        "d": "@include 口径修正：手机端可通过「剧本文件」页接入多个 .gal；单文件文本里直接写仍会报错并给行号。"
      },
      {
        "t": "",
        "d": ".myonl 口径修正：手机端导出/导入带剧本、图片、音频和真视频；电脑端导入目前只还原剧本、图片和音频，真视频要单独带走。"
      },
      {
        "t": "",
        "d": "APK 打包前提写清：电脑端命令行需要 JRE 17+、MYONL_STORE_PASS，并自备 android/keystore/myonl-test.p12；手机端签名仍在浏览器完成，不需要 Java。"
      },
      {
        "t": "",
        "d": "P281 / P289 / P291 里旧的「手机端没有插件实现、成品不演」已划掉或改成当前口径；001 的 Windows 发行包已换成不含 docs/P*.md 的干净包。"
      },
      {
        "t": "",
        "d": "002 起 editor.spec 不再把 docs/P*.md 打进 Windows 发行包；仓库和测试仍保留这些内部过程记录。"
      }
    ],
    "current": false
  }
];
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c];
    });
  }
  window.MYONL_RELEASE_NOTES = NOTES;
  window.MYONLReleaseLogHtml = function () {
    var out = '<div class="m-log-lead">按发版倒序。只列下载新版后能感觉到的变化。</div>';
    for (var i = 0; i < NOTES.length; i++) {
      var n = NOTES[i];
      out += '<div class="m-log-card"><div class="m-log-head">' +
        '<span class="m-log-v">v' + esc(n.version) + '</span>' +
        '<span class="m-log-date">' + esc(n.date) + '</span>' +
        (n.current ? '<span class="m-log-cur">当前</span>' : '') +
        '</div><ul class="m-log-list">';
      for (var j = 0; j < n.items.length; j++) {
        var it = n.items[j];
        out += '<li>' + (it.t ? '<b>' + esc(it.t) + '</b>。 ' : '') +
          esc(it.d) + '</li>';
      }
      out += '</ul></div>';
    }
    out += '<div class="m-log-foot">更早的版本留在项目的 CHANGELOG.md；安装包只带当前版本线的发版摘要。</div>';
    return out;
  };
})();
