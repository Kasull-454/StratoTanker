# Snapshot of the main branch: a pushed commit (the spec cannot name the commit it is in, so it names the one before)
%global commit      ccbf34914af1106206618ef610c484018cb8a595
%global shortcommit %{sub %{commit} 1 8}
%global snapdate    20261209

Name:           stratotanker
Version:        0.10.7
Release:        0.1.%{snapdate}git%{shortcommit}%{?dist}
Summary:        Kirigami application manager for Fedora atomic desktops

License:        Zlib
URL:            https://github.com/Kasull-454/StratoTanker
Source0:        %{url}/archive/%{commit}/StratoTanker-%{shortcommit}.tar.gz

BuildArch:      noarch

BuildRequires:  python3-devel
BuildRequires:  desktop-file-utils
# for %%check: the tests create Qt objects (offscreen)
BuildRequires:  python3-pyqt6
BuildRequires:  python3-requests
BuildRequires:  python3-pyyaml
BuildRequires:  python3-colorama

# python3dist(pyqt6), requests, colorama and pyyaml come from the pyproject dependencies;
# these are the QML side, which no Python metadata knows about
Requires:       python3-pyqt6
Requires:       kf6-kirigami
Requires:       kf6-qqc2-desktop-style
Requires:       qt6-qtdeclarative
Requires:       hicolor-icon-theme

# the tools of the package formats
Recommends:     flatpak
Recommends:     polkit
Suggests:       distrobox

# the same Python package ('bauh') and the same commands
Conflicts:      bauh

%description
StratoTanker is a fork of bauh with a Kirigami interface for KDE Plasma on
Fedora atomic desktops. It searches, installs, updates and removes Flatpak
applications, AppImages, rpm-ostree layered packages, Homebrew packages, Cargo
programs, KDE Store content and ScramJet recipes, and updates the system image
with ujust. A tray icon checks for updates and notifies them.

%prep
%autosetup -n StratoTanker-%{commit}

%generate_buildrequires
%pyproject_buildrequires

%build
%pyproject_wheel

%install
%pyproject_install
%pyproject_save_files bauh

# only StratoTanker in the menu (the bauh interface stays reachable from the 'bauh' command)
desktop-file-install --dir=%{buildroot}%{_datadir}/applications \
    bauh/desktop/stratotanker.desktop
install -Dpm 0644 bauh/view/kirigami/resources/stratotanker.svg \
    %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/stratotanker.svg

%check
export QT_QPA_PLATFORM=offscreen
export XDG_RUNTIME_DIR=$(mktemp -d)
%{python3} -m unittest discover -s tests -t .

%files -f %{pyproject_files}
%license LICENSE
%doc README.md docs/STRATOTANKER.md CHANGELOG.md
%{_bindir}/stratotanker
%{_bindir}/stratotanker-tray
%{_bindir}/bauh
%{_bindir}/bauh-tray
%{_bindir}/bauh-cli
%{_datadir}/applications/stratotanker.desktop
%{_datadir}/icons/hicolor/scalable/apps/stratotanker.svg

%changelog
* Wed Dec 09 2026 Omar - 0.10.7-0.1.20261209gitccbf3491
- First package: snapshot of the main branch
