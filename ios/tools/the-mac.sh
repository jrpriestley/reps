#!/usr/bin/env bash
# Build reps-ios on the-mac, the Mac, from homehub: copy the tree over, then build, or run it
# in the simulator and take screenshots.
#
#   tools/the-mac.sh build              build for the simulator
#   tools/the-mac.sh shots [light|dark] run the demo in the simulator; screenshots to shots/
#                                     (DEVICE="iPad Pro 11-inch (M5)": to shots/ipad/)
#   tools/the-mac.sh testflight         archive, sign and upload a build for TestFlight
#
# Signing and uploads use the App Store Connect API key in the-mac's ~/.appstoreconnect/
# (reps.env says its key and issuer IDs), so nobody signs in to Xcode.
set -euo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
THERE="code/reps-ios"
DEVICE="${DEVICE:-iPhone 17}"
what="${1:-build}"

rsync -a --delete --exclude .git --exclude build --exclude shots "$HERE/" "the-mac:$THERE/"

build() {
    ssh the-mac "set -o pipefail; cd $THERE && xcodebuild -quiet -project Reps.xcodeproj -scheme Reps \
        -configuration Debug -sdk iphonesimulator -derivedDataPath build \
        -destination 'generic/platform=iOS Simulator' build 2>&1 | grep -v '^\\s*$' | tail -30"
}

case "$what" in
build)
    build
    echo "built"
    ;;
shots)
    # Each screen: a name, and what the app is launched with (all demo: no sign-in needed).
    look="${2:-light}"
    out="$HERE/shots"
    case "$DEVICE" in iPad*) out="$HERE/shots/ipad" ;; esac
    build
    mkdir -p "$out"
    # The first launch of a run draws late, so its shot is blank: a throwaway one goes first.
    screens="warm:-demo today:-demo signin: class:-demo,-demoClass settings:-demo,-openTab,me"
    screens="$screens coach:-demo,-openTab,me,-openArea,coach"
    screens="$screens workout:-demo,-openTab,me,-openArea,workout"
    screens="$screens equipment:-demo,-openTab,me,-openArea,equipment"
    screens="$screens app:-demo,-openTab,me,-openArea,app"
    screens="$screens change:-demo,-openPage,change create:-demo,-openPage,create"
    screens="$screens class-create:-demo,-openPage,create,-createKind,class,-createClass,tabata"
    screens="$screens guided:-demo,-demoPlay,guided"
    screens="$screens timed:-demo,-demoPlay,timed"
    screens="$screens timed-hill:-demo,-demoHill,-demoPlay,timed,-demoAt,500"
    screens="$screens timed-effort:-demo,-demoPlay,timed,-demoAt,360"
    screens="$screens timed-hard:-demo,-demoPlay,timed,-demoAt,2157,-demoLive"
    screens="$screens finish:-demo,-demoPlay,timed,-demoAt,99999"
    screens="$screens class-moderate:-demo,-demoClass,-demoPlay,timed,-demoAt,400"
    screens="$screens class-hard:-demo,-demoClass,-demoPlay,timed,-demoAt,470,-demoLive"
    screens="$screens week:-demo,-openTab,week history:-demo,-openTab,history"
    screens="$screens past:-demo,-openScreen,past adjust:-demo,-openScreen,adjust"
    screens="$screens guide:-demo,-openScreen,guide add:-demo,-openScreen,add"
    screens="$screens progress:-demo,-openTab,history,-historyView,progress"
    screens="$screens mixes:-demo,-openScreen,mixes mix:-demo,-openScreen,mix"
    screens="$screens stage:-demo,-openScreen,stage"
    screens="$screens workouts:-demo,-openScreen,workouts create-saved:-demo,-openScreen,createSaved"
    screens="$screens music:-demo,-openScreen,music"
    screens="$screens theme:-demo,-openScreen,theme"
    screens="$screens builder:-demo,-openScreen,builder builder-new:-demo,-openScreen,builderNew"
    screens="$screens builder-edit:-demo,-openScreen,builder,-builderEdit"
    screens="$screens builder-add:-demo,-openScreen,builder,-builderAdd"
    screens="$screens builder-steps:-demo,-openScreen,builder,-builderSteps"
    screens="$screens builder-step:-demo,-openScreen,builder,-builderStep"
    screens="$screens create-build:-demo,-openPage,create,-createKind,build"
    screens="$screens writing:-demo,-demoBusy,-openPage,create,-createKind,describe"
    screens="$screens today-pull:-demo,-demoPull"
    if [ -n "${ONLY:-}" ]; then  # ONLY="today today-pull": just those (after the warm-up)
        kept="warm:-demo"
        for screen in $screens; do
            case " $ONLY " in *" ${screen%%:*} "*) kept="$kept $screen" ;; esac
        done
        screens="$kept"
    fi
    ssh the-mac "set -e; cd $THERE
        xcrun simctl boot '$DEVICE' 2>/dev/null || true
        xcrun simctl bootstatus '$DEVICE' -b >/dev/null
        xcrun simctl ui '$DEVICE' appearance $look
        xcrun simctl install '$DEVICE' build/Build/Products/Debug-iphonesimulator/Reps.app
        for screen in $screens; do
            name=\${screen%%:*}; args=\$(echo \${screen#*:} | tr , ' ')
            xcrun simctl terminate '$DEVICE' io.github.jrpriestley.reps 2>/dev/null || true
            xcrun simctl launch '$DEVICE' io.github.jrpriestley.reps \${=args} >/dev/null  # zsh: split
            sleep 4
            xcrun simctl io '$DEVICE' screenshot --type=png /tmp/reps-\$name-$look.png >/dev/null
        done"
    for screen in ${screens#warm:-demo }; do
        scp -q "the-mac:/tmp/reps-${screen%%:*}-$look.png" "$out/"
    done
    echo "${out#$HERE/} in $look"
    ;;
testflight)
    number="$(date -u +%Y%m%d%H%M)"  # each upload's must be higher than the last
    # Signed by hand, for the App Store: the Apple Distribution certificate (its key made on
    # the-mac, never anywhere else) and the "reps App Store" profile, made with tools/asc.py.
    # They live in a keychain of their own, its password beside the API key: the login
    # keychain is locked over ssh. It is the default only while this runs.
    ssh the-mac "set -euo pipefail; cd $THERE
        source ~/.appstoreconnect/reps.env
        password=\$(cat ~/.appstoreconnect/keychain-password)
        kept=~/Library/Keychains/reps-build.keychain-db
        [ -f \$kept ] || security create-keychain -p \$password reps-build.keychain
        security unlock-keychain -p \$password reps-build.keychain
        security set-keychain-settings reps-build.keychain
        security list-keychains -d user -s reps-build.keychain login.keychain
        security default-keychain -d user -s reps-build.keychain
        trap 'security default-keychain -d user -s login.keychain' EXIT
        key=~/.appstoreconnect/AuthKey_\$KEY_ID.p8
        signing=(-allowProvisioningUpdates -authenticationKeyPath \"\$key\"
                 -authenticationKeyID \$KEY_ID -authenticationKeyIssuerID \$ISSUER_ID)
        rm -rf build/Reps.xcarchive build/upload
        xcodebuild -quiet -project Reps.xcodeproj -scheme Reps -configuration Release \
            -destination 'generic/platform=iOS' -archivePath build/Reps.xcarchive \
            CURRENT_PROJECT_VERSION=$number CODE_SIGN_STYLE=Manual \
            CODE_SIGN_IDENTITY='Apple Distribution' \
            PROVISIONING_PROFILE_SPECIFIER='reps App Store' archive
        xcodebuild -quiet -exportArchive -archivePath build/Reps.xcarchive \
            -exportOptionsPlist tools/upload.plist -exportPath build/upload \"\${signing[@]}\""
    echo "build $number sent to TestFlight"
    ;;
*)
    echo "build, shots or testflight" >&2
    exit 2
    ;;
esac
