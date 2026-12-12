// loon-change: SMZDM in-place compaction and lazy serialization v3; upstream zirawell/R-Store@c3364aa3ca23a104d135edd2d03ea20ff2c2ca59
/********************************
SMZDM Remove Ads - Version 1.0
Checkout Source -
1.https://raw.githubusercontent.com/ZenmoFeiShi/Qx/main/Smzdm.js
2.https://raw.githubusercontent.com/fmz200/wool_scripts/main/Scripts/smzdm/smzdm_ads.js
Please note that you may need to reinstall app for script to work.

QuantumultX rewrite link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/QuanX/Adblock/App/S/什么值得买/rewrite/smzdm.conf

Surge module link:
https://raw.githubusercontent.com/zirawell/R-Store/main/Rule/Surge/Adblock/App/S/什么值得买/smzdm.sgmodule
********************************/

const url = $request.url;
if (!$response.body) {
    $done({});
} else {
let body = $response.body;
// loon-change: SMZDM pre-parse supported-route gate v1
// loon-change: SMZDM single-pass cached route dispatch v1
const isHomepageApi = url.includes("/home") && url.includes("homepage-api");
const route =
    url.includes("/vip") ? "vip" :
    url.includes("/util/update") ? "utilUpdate" :
    url.includes("/util/loading") ? "utilLoading" :
    url.includes("/home/list") ? "homeList" :
    isHomepageApi ? "homepageApi" :
    url.includes("/publish/get_bubble") ? "publishBubble" :
    url.includes("/app/home") ? "appHome" :
    url.includes("/detail_modul/user_related_modul") ? "detailRelated" :
    (url.includes("/ranking_list/articles") || url.includes("/sou/list_v")) ? "ranking" :
    url.includes("/sou/filter/tags/hot_tags") ? "hotTags" : "";
if (route === "" && !isHomepageApi) {
    $done({});
} else {
let obj = JSON.parse(body);

let modified = false;
// loon-change: SMZDM callback-free fused array compaction v1
function compactSmzdmByMode(items, mode) {
    const length = items.length;
    let write = 0;
    if (mode === "component") {
        for (let read = 0; read < length; read++) {
            const item = items[read];
            const type = item.zz_type;
            if (type === "circular_banner" || type === "fixed_banner" || type === "filter" || type === "list") {
                if (write !== read) items[write] = item;
                const position = write + 1;
                if (item.pos !== position) { item.pos = position; modified = true; }
                write++;
            }
        }
    } else if (mode === "functions") {
        for (let read = 0; read < length; read++) {
            const item = items[read];
            const type = item.type;
            if (type === "message") {
                if (write !== read) items[write] = item;
                const position = write + 1;
                if (item.pos !== position) { item.pos = position; modified = true; }
                write++;
            }
        }
    } else if (mode === "appHome") {
        for (let read = 0; read < length; read++) {
            const item = items[read];
            const id = item.id;
            if (id === "40" || id === "20") {
                if (write !== read) items[write] = item;
                const position = write + 1;
                if (item.pos !== position) { item.pos = position; modified = true; }
                write++;
            }
        }
    } else if (mode === "rankingRows") {
        for (let read = 0; read < length; read++) {
            const item = items[read];
            const modelType = item.model_type;
            if (modelType !== "ads") {
                if (write !== read) items[write] = item;
                write++;
            }
        }
    } else if (mode === "hotTags") {
        for (let read = 0; read < length; read++) {
            const item = items[read];
            const position = item.pos;
            if (position) {
                if (write !== read) items[write] = item;
                write++;
            }
        }
    } else if (mode === "services") {
        for (let read = 0; read < length; read++) {
            const item = items[read];
            const type = item.type;
            if (type === "articel_manage" || type === "199794" || type === "199796") {
                if (write !== read) items[write] = item;
                const position = write + 1;
                if (item.pos !== position) { item.pos = position; modified = true; }
                write++;
            }
        }
    } else if (mode === "adRows") {
        for (let read = 0; read < length; read++) {
            const item = items[read];
            const hasAdBanner = item?.hasOwnProperty("ad_banner_id");
            if (!hasAdBanner) {
                const ad = item?.ad;
                if (ad !== "ad_campaign_id_" && ad !== "ad_campaign_name" && ad !== "abs_position") {
                    if (write !== read) items[write] = item;
                    write++;
                }
            }
        }
    } else {
        return items;
    }
    if (write !== length) {
        items.length = write;
        modified = true;
    }
    return items;
}

function deleteIfPresent(target, key) {
    if (target != null && Object.prototype.hasOwnProperty.call(target, key)) {
        delete target[key];
        modified = true;
    }
}




if (isHomepageApi) {
    // loon-change: SMZDM homepage recursive no-op property-write elision v1
    const recursivelyFilterByCellType = (data) => {
        if (Array.isArray(data)) {
            const length = data.length;
            let write = 0;
            for (let read = 0; read < length; read++) {
                const item = recursivelyFilterByCellType(data[read]);
                if (item) {
                    if (write !== read) data[write] = item;
                    write++;
                }
            }
            if (write !== length) {
                data.length = write;
                modified = true;
            }
        } else if (data !== null && typeof data === "object") {
            const cellType = data.cell_type;
            if (cellType === "23008" || cellType === "23005" || cellType === "23024") {
                modified = true;
                return null;
            }
            for (const key in data) {
                const child = data[key];
                const filteredChild = recursivelyFilterByCellType(child);
                if (filteredChild !== child || !Object.prototype.hasOwnProperty.call(data, key)) data[key] = filteredChild;
            }
        }
        return data;
    };

    const hasHomepageData = Object.prototype.hasOwnProperty.call(obj, "data");
    const homepageData = obj.data;
    const filteredHomepageData = recursivelyFilterByCellType(homepageData);
    if (filteredHomepageData !== homepageData || !hasHomepageData) {
        obj.data = filteredHomepageData;
    }
}

if (route === "vip") {
    if (obj?.data?.big_banner) {
        deleteIfPresent(obj.data, "big_banner");
    }
    if (obj?.data?.top_banner) {
        deleteIfPresent(obj.data, "top_banner");
    }
    if (obj?.data?.yaoqingshaiwu) {
        deleteIfPresent(obj.data, "yaoqingshaiwu");
    }
    // 个人中心广告
    if (url.includes("/creator_user_center")) {
        if (!obj.data || typeof obj.data !== "object" || Array.isArray(obj.data) || Object.keys(obj.data).length > 0) {
            obj.data = {};
            modified = true;
        }
    } else if (url.includes("/bottom_card_list")) {
        if (obj?.data?.rows) {
            deleteIfPresent(obj.data, "rows");
        }
    }
} else if (route === "utilUpdate") {
    if (obj?.data?.ad_black_list) {
        deleteIfPresent(obj.data, "ad_black_list");
    }
    // 弹窗图片广告
    if (obj?.data?.operation_float) {
        deleteIfPresent(obj.data, "operation_float");
    }
    if (obj?.data?.haojia_widget) {
        deleteIfPresent(obj.data, "haojia_widget");
    }
} else if (route === "utilLoading") {
    if (obj?.data) {
        deleteIfPresent(obj, "data");
    }
} else if (route === "homeList") {
    if (obj?.data?.banner_v2) {
        deleteIfPresent(obj.data, "banner_v2");
    }
} else if (route === "homepageApi") {
    compactSmzdmByMode(obj.data.component, "component");
    if (obj?.data?.functions) {
        compactSmzdmByMode(obj.data.functions, "functions");
    }
} else if (route === "publishBubble") {
    if (obj?.data) {
        deleteIfPresent(obj, "data");
    }
} else if (route === "appHome") {
    if (obj?.data) {
        compactSmzdmByMode(obj.data, "appHome");
    }
} else if (route === "detailRelated") {
    // 详情页广告
    if (obj?.data?.super_coupon) {
        deleteIfPresent(obj.data, "super_coupon");
    }
} else if (route === "ranking") {
    // 排行榜广告&搜索结果广告
    compactSmzdmByMode(obj.data.rows, "rankingRows");
} else if (route === "hotTags") {
    // 搜索热榜广告
    compactSmzdmByMode(obj.data.search_hot.home, "hotTags");
    if (obj?.data?.tonglan) {
        deleteIfPresent(obj.data, "tonglan");
    }
    if (obj?.data?.hongbao) {
        deleteIfPresent(obj.data, "hongbao");
    }
}
if (obj?.data?.services) {
    compactSmzdmByMode(obj.data.services, "services");
}
if (obj?.data?.widget) {
    deleteIfPresent(obj.data, "widget");
}
if (obj?.data?.operation_float_screen) {
    deleteIfPresent(obj.data, "operation_float_screen");
}
if (obj?.data?.rows?.length > 0) {
    compactSmzdmByMode(obj.data.rows, "adRows");
}

if (modified) {
    body = JSON.stringify(obj);
    $done({body});
} else {
    $done({});
}
}
}
